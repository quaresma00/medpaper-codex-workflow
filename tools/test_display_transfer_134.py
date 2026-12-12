"""Synthetic production regressions for Unicode R and medical table presentation."""
import copy
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font

from figures.render_r import render
from manuscript.build_docx import normalize_docx, audit_docx
from tables.threeline import write_table
import test_r_figures as r_fixture
from test_source_aligned import DEFAULT_STYLE
from wfcore.wordtables import append_tables, table_problems


class DisplayTransferTests(unittest.TestCase):
    @staticmethod
    def keep_preview(source, name):
        destination = os.environ.get('MEDPAPER_TEST_PREVIEW_DIR')
        if destination:
            target = Path(destination); target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target / name)

    def r_fixture(self):
        fixture = r_fixture.RFigureTests(); fixture.setUp(); self.addCleanup(fixture.doCleanups)
        fixture.require_r()
        return fixture

    def test_r_utf8_source_labels_and_path_survive_legacy_ascii_environment(self):
        f = self.r_fixture()
        entry = copy.deepcopy(f.entry)
        entry['script'] = '05_figures/out/clinical_分组.R'
        code = f.script.read_text(encoding='utf-8').replace(
            'labs(x="Adjusted odds ratio (95% CI)", y="Patient group")',
            'labs(x="Adjusted odds ratio (95% CI)", y="Age ≥ 65 years")')
        code = '# Medical wording: 临床分组\n' + code + '\nstopifnot(identical("≥", "\\u2265"))\n'
        f.text(entry['script'], code)
        f.data('01_protocol/artifact_plan.json', {'main_figures': [entry]})
        with patch.dict(os.environ, {'LC_ALL': 'C', 'LANG': 'C'}):
            result = render(f.project, 'Figure 1')
        audit = json.loads(Path(result['audit']).read_text(encoding='utf-8'))
        self.assertIn('Age ≥ 65 years', audit['figure_text'])
        self.assertNotIn('\ufffd', ''.join(audit['figure_text']))
        self.keep_preview(result['png'], 'unicode-r-134.png')

    def test_native_nested_patchwork_keeps_every_actual_component(self):
        f = self.r_fixture()
        code = f.script.read_text(encoding='utf-8')
        code = code.replace('medpaper_save(p, "05_figures/out/Figure1", width="double", height_mm=75)', '''
library(patchwork)
p$layers <- Filter(function(layer) !inherits(layer$geom,"GeomText"), p$layers)
combined <- (p | p) / p + plot_annotation(tag_levels="A")
medpaper_save(combined,"05_figures/out/Figure1",width="double",height_mm=150)
''')
        f.script.write_text(code, encoding='utf-8')
        result = render(f.project, 'Figure 1')
        art = json.loads(Path(result['audit']).read_text(encoding='utf-8'))
        self.assertEqual(art['runtime']['structure_coverage']['components'], 3)
        self.assertTrue(art['runtime']['structure_coverage']['complete'])
        self.assertEqual(len(art['runtime']['panels']), 3)
        self.assertTrue({'A', 'B', 'C'} <= set(art['figure_text']))
        self.keep_preview(result['png'], 'nested-r-134.png')
        # A wrapped grid panel is retained but cannot gain false layer coverage.
        f.script.write_text(code.replace('combined <- (p | p) / p + plot_annotation(tag_levels="A")',
            'w <- wrap_elements(full=ggplotGrob(p))\ncombined <- p | w'), encoding='utf-8')
        result = render(f.project, 'Figure 1')
        art = json.loads(Path(result['audit']).read_text(encoding='utf-8'))
        self.assertEqual(art['runtime']['structure_coverage']['components'], 2)
        self.assertFalse(art['runtime']['structure_coverage']['complete'])

    def word_fixture(self):
        folder = tempfile.TemporaryDirectory(prefix='medical-table-134-')
        self.addCleanup(folder.cleanup)
        project = Path(folder.name)
        source = project / 'Table1.xlsx'
        write_table(source, 'Table 1', 'Table 1. Characteristics of the study population.',
                    ['Characteristic', 'Group A', 'Group B'],
                    [['Sex', None, None], ['Female', '58 (58.0)', '62 (62.0)'],
                     ['Male', '42 (42.0)', '38 (38.0)'], ['Comorbidities', None, None],
                     ['Diabetes mellitus', '20 (20.0)', '24 (24.0)'],
                     ['Hypertension', '38 (38.0)', '42 (42.0)']],
                    ['Values are n (%). All values are synthetic software-test data.'],
                    align=['left', 'right', 'right'], col_widths=[36, 15, 15],
                    group_rows=[0, 3], indent_rows=[1, 2, 4, 5])
        book = load_workbook(source); sheet = book.active
        sheet.merge_cells('A3:C3')
        sheet['A3'].alignment = Alignment(horizontal='left')
        sheet['A3'].font = Font(name='Aptos', color='0000FF', size=22, bold=True)
        sheet['A7'].font = Font(italic=True, color='FF0000')
        book.save(source); book.close()
        entry = {'id': 'Table 1', 'file': source.name, 'sheet': 'Table 1', 'orientation': 'portrait'}
        return project, source, entry

    def test_word_keeps_clinical_hierarchy_and_alignment_under_journal_typography(self):
        project, source, entry = self.word_fixture()
        doc = Document()
        append_tables(doc, project, [entry], DEFAULT_STYLE, inline=True)
        output = project / 'clinical_table.docx'
        doc.save(output); normalize_docx(output, DEFAULT_STYLE, 'supplementary_tables')
        returned = Document(output); table = returned.tables[0]
        self.assertTrue(table.cell(1, 0).paragraphs[0].runs[0].bold)
        self.assertTrue(table.cell(4, 0).paragraphs[0].runs[0].bold)
        self.assertAlmostEqual(table.cell(2, 0).paragraphs[0].paragraph_format.left_indent.inches, .16, places=2)
        self.assertEqual(table.cell(2, 1).paragraphs[0].alignment, WD_ALIGN_PARAGRAPH.RIGHT)
        self.assertTrue(table.cell(5, 0).paragraphs[0].runs[0].italic)
        self.assertEqual(table.cell(2, 1).text, '58 (58.0)')
        self.assertEqual(table_problems(returned), [])
        self.assertEqual(audit_docx(output, DEFAULT_STYLE, 'supplementary_tables'), [])
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        self.assertEqual(run.font.name, DEFAULT_STYLE['font_family'])
                        self.assertEqual(str(run.font.color.rgb), '000000')
        self.keep_preview(output, 'clinical-table-134.docx')

    def test_column_preferences_and_orientation_remain_bounded_by_target(self):
        project, source, entry = self.word_fixture()
        doc = Document(); append_tables(doc, project, [entry], DEFAULT_STYLE, inline=True)
        original = doc.tables[0].columns[0].width.twips
        book = load_workbook(source); sheet = book.active
        sheet.column_dimensions['A'].width = 70
        sheet.page_setup.orientation = 'landscape'; book.save(source); book.close()
        same_page = Document(); append_tables(same_page, project, [entry], DEFAULT_STYLE, inline=True)
        table = same_page.tables[0]
        self.assertGreater(table.columns[0].width.twips, original)
        section = same_page.sections[-1]
        self.assertEqual(section.orientation, WD_ORIENT.PORTRAIT)
        self.assertEqual(sum(column.width.twips for column in table.columns),
                         section.page_width.twips - section.left_margin.twips - section.right_margin.twips)
        entry['orientation'] = 'auto'
        auto = Document(); append_tables(auto, project, [entry], DEFAULT_STYLE, inline=True)
        self.assertEqual(auto.sections[-1].orientation, WD_ORIENT.LANDSCAPE)


if __name__ == '__main__': unittest.main(verbosity=2)
