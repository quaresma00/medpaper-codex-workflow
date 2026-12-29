# Shared, deterministic R publication graphics. No model fitting or package installation.
medpaper_require <- function(packages) {
  missing <- packages[!vapply(packages, requireNamespace, logical(1), quietly = TRUE)]
  if (length(missing)) stop("Missing R packages: ", paste(missing, collapse = ", "),
                            ". Restore the study's renv environment; do not switch languages silently.")
}

medpaper_theme <- function(base_size = 10, family = "Arial") {
  medpaper_require("ggplot2")
  ggplot2::theme_classic(base_size = base_size, base_family = family) +
    ggplot2::theme(text = ggplot2::element_text(colour = "black"),
                   axis.line = ggplot2::element_line(linewidth = 0.25),
                   axis.ticks = ggplot2::element_line(linewidth = 0.25),
                   legend.position = "bottom", legend.title = ggplot2::element_blank(),
                   plot.margin = ggplot2::margin(4, 4, 4, 4, unit = "mm"),
                   plot.background = ggplot2::element_rect(fill = "white", colour = NA))
}

medpaper_palette <- c("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9")

# Optional journal-inspired colours; not a journal requirement or a quality certificate.
medpaper_colours <- function(n, palette="okabe_ito") {
  if (length(n)!=1L || !is.finite(n) || n<1 || n!=as.integer(n)) stop("Positive integer colour count required")
  if (palette=="okabe_ito") {
    if(n>length(medpaper_palette)) stop("Choose an explicit palette for more groups; do not recycle colours")
    return(medpaper_palette[seq_len(n)])
  }
  palettes <- c(nejm="pal_nejm", lancet="pal_lancet", jama="pal_jama", jco="pal_jco")
  if(!palette %in% names(palettes)) stop("Unknown selected palette")
  medpaper_require("ggsci")
  colours <- getExportedValue("ggsci",palettes[[palette]])()(n)
  if(length(colours)!=n || anyNA(colours)) stop("Selected palette does not support this group count")
  colours
}

# Independent panel letters at the outer upper-left corner; titles remain separate.
# Supply these same component plots to medpaper_save(..., panels=panels).
medpaper_compose <- function(panels, ncol = 1L, labels = LETTERS[seq_along(panels)]) {
  medpaper_require(c("ggplot2", "patchwork"))
  if (!is.list(panels) || length(panels)<2L || length(labels)!=length(panels) ||
      anyNA(labels) || anyDuplicated(labels) || any(!grepl("^[A-Z]$", labels)) ||
      length(ncol)!=1L || !is.finite(ncol) || ncol<1L || ncol!=as.integer(ncol) || ncol>length(panels))
    stop("Use actual component panels, unique uppercase labels and valid column count.")
  (patchwork::wrap_plots(panels, ncol=as.integer(ncol)) +
     patchwork::plot_annotation(tag_levels=list(labels))) &
    ggplot2::theme(plot.tag.position=c(0,1),
                   plot.tag=ggplot2::element_text(size=10,face="bold",hjust=0,vjust=1,colour="black"),
                   plot.margin=ggplot2::margin(6,4,4,6,unit="mm"))
}

# Display strings only: never rename data levels, populations or model objects.
medpaper_label <- function(value, code_only=FALSE) {
  if (!is.character(value)) return(value)
  policy <- jsonlite::fromJSON(Sys.getenv("MEDPAPER_LABEL_POLICY", "{}"))
  # Preserve existing producer scripts with internal snake_case or qualified keys.
  # Plain title and axis wording never opts itself into a clinical lookup.
  eligible <- !code_only | grepl("^[A-Za-z][[:alnum:]]*([_.][[:alnum:]]+)+$", value)
  if (any(eligible & value %in% policy$ambiguous_labels))
    stop("Ambiguous figure label. Supply an unambiguous dictionary key for each clinical source.")
  if (length(policy$labels)) {
    indices <- match(value, names(policy$labels))
    selected <- eligible & !is.na(indices)
    value[selected] <- unlist(policy$labels, use.names=FALSE)[indices[selected]]
  }
  if (!is.null(policy$spelling) && grepl("^american|^en-us$|^us$", policy$spelling, ignore.case = TRUE)) policy$spelling <- "american"
  if (!is.null(policy$spelling) && grepl("^british|^en-gb$|^uk$", policy$spelling, ignore.case = TRUE)) policy$spelling <- "british"
  pairs <- c(colour="color", colours="colors", centre="center", centres="centers", tumour="tumor", randomised="randomized", analysed="analyzed", modelling="modeling")
  if (identical(policy$spelling, "british")) pairs <- stats::setNames(names(pairs), pairs)
  if (!is.null(policy$spelling) && nzchar(policy$spelling)) for (word in names(pairs)) value <- gsub(paste0("\\b", word, "\\b"), pairs[[word]], value)
  value
}

medpaper_number <- function(value) {
  policy <- jsonlite::fromJSON(Sys.getenv("MEDPAPER_LABEL_POLICY", "{}"))
  mark <- if (is.null(policy$number_format$thousands)) "" else policy$number_format$thousands
  if (identical(mark, "thin")) mark <- "\u2009"
  format(value, trim = TRUE, scientific = FALSE, big.mark = mark)
}

medpaper_result <- function(relative_path) {
  medpaper_require("jsonlite")
  allowed <- jsonlite::fromJSON(Sys.getenv("MEDPAPER_SOURCE_RESULTS", "[]"))
  if (!relative_path %in% allowed) stop("Undeclared figure result input: ", relative_path)
  jsonlite::fromJSON(file.path(Sys.getenv("MEDPAPER_PROJECT"), relative_path), simplifyVector = FALSE)
}

medpaper_bar_zero <- function(built, geom_names) {
  groups <- list()
  for (d in built$data[geom_names %in% c("GeomBar", "GeomCol")]) for (i in seq_len(nrow(d))) {
    flip <- "flipped_aes" %in% names(d) && isTRUE(d$flipped_aes[i])
    edge <- sort(if (flip) c(d$xmin[i], d$xmax[i]) else c(d$ymin[i], d$ymax[i]))
    pos <- if (flip) d$y[i] else d$x[i]
    panel <- as.integer(d$PANEL[i])
    limits <- built$layout$panel_params[[panel]][[if (flip) "x.range" else "y.range"]]
    if (length(edge) != 2L || any(!is.finite(edge)) || length(limits) != 2L || min(limits) > 1e-8 || max(limits) < -1e-8) return(FALSE)
    key <- paste(panel, flip, round(pos, 8), sep = ":")
    groups[[key]] <- rbind(groups[[key]], edge)
  }
  for (edges in groups) {
    edges <- matrix(edges, ncol = 2L); edges <- edges[order(edges[, 1]), , drop = FALSE]
    lo <- edges[1, 1]; hi <- edges[1, 2]
    if (nrow(edges) > 1L) for (i in 2:nrow(edges)) {
      if (edges[i, 1] > hi + 1e-8) return(FALSE)
      hi <- max(hi, edges[i, 2])
    }
    if (lo > 1e-8 || hi < -1e-8) return(FALSE)
  }
  TRUE
}

medpaper_structure_known <- function(plot) {
  # Patchwork wrappers inherit ggplot but their built GeomBlank is only a
  # placeholder for the real grid content. Never call that complete coverage.
  if (!inherits(plot, "ggplot") || inherits(plot, c("wrapped_patch", "patch", "spacer"))) return(FALSE)
  if (inherits(plot, "patchwork") && length(plot$patches$plots))
    return(all(vapply(plot$patches$plots, medpaper_structure_known, logical(1))))
  TRUE
}

# Use patchwork's component accessor, preserving wrapped grid objects as
# unmeasurable components instead of dropping them from the inspection scope.
medpaper_extract_panels <- function(plot) {
  if (!inherits(plot, "patchwork")) return(list(plot))
  unlist(lapply(as.list(plot), medpaper_extract_panels), recursive = FALSE)
}

medpaper_layers <- function(plot) {
  # Observe ggplot's built layers, not user-supplied booleans for mandatory elements.
  if (!medpaper_structure_known(plot)) return(NULL)
  built <- ggplot2::ggplot_build(plot)
  geom_names <- vapply(built$plot$layers, function(x) class(x$geom)[1], character(1))
  summary <- lapply(seq_along(geom_names), function(i) {
    d <- built$data[[i]]
    list(geom = geom_names[i], rows = nrow(d),
         xintercept = if ("xintercept" %in% names(d)) unique(d$xintercept) else numeric(),
         slope = if ("slope" %in% names(d)) unique(d$slope) else numeric(),
         intercept = if ("intercept" %in% names(d)) unique(d$intercept) else numeric(),
         ymin = if ("ymin" %in% names(d)) min(d$ymin, na.rm = TRUE) else NULL,
         xmin = if ("xmin" %in% names(d)) min(d$xmin, na.rm = TRUE) else NULL,
         shape = if ("shape" %in% names(d)) unique(d$shape) else numeric(),
         group_sizes = if ("group" %in% names(d)) as.integer(table(d$group)) else integer())
  })
  g <- ggplot2::ggplotGrob(plot)
  legends <- grepl("^guide-box", g$layout$name)
  has_legend <- any(vapply(g$grobs[legends], function(x) !inherits(x, "zeroGrob"), logical(1)))
  label <- function(name) {
    x <- built$plot$labels[[name]]
    if (is.null(x)) "" else paste(as.character(x), collapse = " ")
  }
  ranges <- lapply(built$layout$panel_params, function(x) list(x = x$x.range, y = x$y.range))
  list(layers = summary, bar_baseline_zero = medpaper_bar_zero(built, geom_names), x_label = label("x"), y_label = label("y"),
       text_roles = list(title = label("title"), subtitle = label("subtitle"), caption = label("caption"),
                         layer_labels = unique(unlist(lapply(built$data, function(d) if ("label" %in% names(d)) as.character(d$label) else character())))),
       legend = has_legend, ranges = ranges)
}

# Observe semantic text slots, including nested patchwork components and named grid
# subtitle grobs. Untagged free text still needs actual medical/visual reading.
medpaper_text_roles <- function(plot) {
  roles <- list()
  add <- function(role, value, location) {
    if (is.null(value) || inherits(value, "waiver")) return(invisible(NULL))
    text <- paste(as.character(value), collapse=" ")
    if (nzchar(trimws(text))) roles[[length(roles)+1L]] <<- list(role=role, text=text, location=location)
  }
  labels <- function(grob) {
    if (inherits(grob, "zeroGrob")) return(character())
    out <- if (inherits(grob, "text")) as.character(grob$label) else character()
    if (length(grob$grobs)) out <- c(out, unlist(lapply(grob$grobs, labels)))
    if (length(grob$children)) out <- c(out, unlist(lapply(grob$children, labels)))
    out
  }
  visit <- function(item, location) {
    if (inherits(item, "ggplot")) {
      for (name in c("title", "subtitle", "caption", "x", "y")) add(name, item$labels[[name]], location)
      if (inherits(item, "patchwork")) {
        for (name in c("title", "subtitle", "caption")) add(name, item$patches$annotation[[name]], paste0(location,"/annotation"))
        for (i in seq_along(item$patches$plots)) visit(item$patches$plots[[i]], paste0(location,"/panel",i))
      }
    } else if (inherits(item, c("grob", "gTree", "gtable"))) {
      if (grepl("(^|[._-])subtitle([._-]|$)", if (is.null(item$name)) "" else item$name)) add("subtitle", labels(item), location)
      if (inherits(item, "gtable")) for (i in seq_along(item$grobs)) {
        name <- item$layout$name[i]
        if (grepl("^subtitle($|-)",name)) add("subtitle",labels(item$grobs[[i]]),paste0(location,"/",name))
        visit(item$grobs[[i]],paste0(location,"/",name))
      }
      if (length(item$children)) for (i in seq_along(item$children)) visit(item$children[[i]],paste0(location,"/child",i))
    }
  }
  visit(plot,"plot")
  roles
}

# Measure the actual component background viewports on the active SVG device.
# Nested/ambiguous layouts remain visual readings, never an assumed equal grid.
medpaper_panel_bounds <- function(plot, count) {
  if (!inherits(plot, "patchwork") || count < 2L) return(NULL)
  tryCatch({
    grid::grid.force()
    view <- grid::grid.ls(viewports=TRUE, grobs=FALSE, print=FALSE)
    names <- view$name[view$vpPath == "ROOT::layout" & grepl("^background-[0-9]+\\.", view$name)]
    ids <- as.integer(sub("^background-([0-9]+)\\..*$", "\\1", names))
    if (!identical(sort(ids), seq_len(count))) return(NULL)
    size <- grDevices::dev.size("in")
    bounds <- lapply(names[order(ids)], function(name) {
      grid::seekViewport(name)
      on.exit(grid::upViewport(0))
      lo <- grid::deviceLoc(grid::unit(0, "npc"), grid::unit(0, "npc"), valueOnly=TRUE)
      hi <- grid::deviceLoc(grid::unit(1, "npc"), grid::unit(1, "npc"), valueOnly=TRUE)
      c(lo$x/size[1], 1-hi$y/size[2], hi$x/size[1], 1-lo$y/size[2])
    })
    valid <- function(b) all(is.finite(b)) && all(b >= 0 & b <= 1) && b[1]<b[3] && b[2]<b[4]
    if (all(vapply(bounds, valid, logical(1)))) bounds else NULL
  }, error=function(e) NULL)
}

medpaper_save <- function(plot, stem, width = "single", height_mm = 75, dpi = 600,
                         panels = NULL, tiff = FALSE) {
  medpaper_require(c("ggplot2", "jsonlite", "ragg", "svglite", "systemfonts"))
  if (is.null(panels) || (length(panels) == 1L && identical(panels[[1]], plot)))
    panels <- medpaper_extract_panels(plot)
  text_roles <- medpaper_text_roles(plot)
  subtitles <- Filter(function(x) identical(x$role,"subtitle"),text_roles)
  # Check the actual composition as well as explicitly declared components. Do
  # not erase text silently: move explanatory prose to the external figure legend.
  for (panel in panels) subtitles <- c(subtitles,Filter(function(x) identical(x$role,"subtitle"),medpaper_text_roles(panel)))
  if (length(subtitles)) stop("Figure subtitles are not allowed. Remove the subtitle in plotting source; place needed explanation in the relevant legend, Methods or Results while retaining necessary clinical labels.")
  apply_labels <- function(item) {
    if (inherits(item, "ggplot")) for (name in c("title", "subtitle", "caption", "x", "y")) if (is.character(item$labels[[name]])) item$labels[[name]] <- medpaper_label(item$labels[[name]],code_only=TRUE)
    policy <- jsonlite::fromJSON(Sys.getenv("MEDPAPER_LABEL_POLICY", "{}"))
    if (inherits(item, "ggplot") && length(policy$number_format)) for (scale in item$scales$scales) if (!scale$is_discrete() && inherits(scale$labels, "waiver")) scale$labels <- medpaper_number
    item
  }
  plot <- apply_labels(plot); panels <- lapply(panels, apply_labels)
  text_roles <- medpaper_text_roles(plot)
  output <- Sys.getenv("MEDPAPER_RENDER_STEM")
  if (!nzchar(output)) stop("Use tools/figures/render_r.py; a managed staging directory is required.")
  if (basename(stem) != basename(output)) stop("Figure script stem differs from the requested plan entry.")
  widths <- c(single = 90, `1.5` = 140, double = 180)
  policy <- jsonlite::fromJSON(Sys.getenv("MEDPAPER_LABEL_POLICY", "{}"))
  if (!is.null(policy$column_width_mm_single)) widths["single"] <- policy$column_width_mm_single
  if (!is.null(policy$column_width_mm_double)) widths["double"] <- policy$column_width_mm_double
  if (!width %in% names(widths) || !is.finite(height_mm) || height_mm <= 0 || dpi < 300)
    stop("Invalid publication dimensions/resolution")
  if (!inherits(plot, c("ggplot", "grob", "gTree", "gtable")))
    stop("Plot must be a ggplot/patchwork or grid grob; use the dedicated R package's grid/ggplot export.")
  if (!is.list(panels) || !length(panels)) stop("No actual figure components available for inspection.")
  dir.create(dirname(output), recursive = TRUE, showWarnings = FALSE)
  # Grid measures font metrics on the active device. Opening the same system-font SVG
  # device first prevents a default PostScript device from rejecting installed Arial.
  svglite::svglite(paste0(output, ".svg"), width = unname(widths[width]) / 25.4,
                   height = height_mm / 25.4, bg = "white")
  svg_device <- grDevices::dev.cur()
  on.exit(if (grDevices::dev.cur() == svg_device) grDevices::dev.off(), add = TRUE)
  metadata <- list(schema_version = 1L, engine = "R", width_class = width,
                   size_mm = c(unname(widths[width]), height_mm), dpi = dpi,
                   text_roles = text_roles,
                   structure_coverage = list(components = length(panels),
                     ggplot_components = sum(vapply(panels, medpaper_structure_known, logical(1))),
                     complete = medpaper_structure_known(plot) && length(panels) > 0L &&
                       all(vapply(panels, medpaper_structure_known, logical(1)))),
                   panels = Filter(Negate(is.null), lapply(panels, medpaper_layers)),
                   r_version = R.version.string,
                   packages = setNames(lapply(c("ggplot2", "jsonlite", "ragg", "svglite", "systemfonts"),
                         function(p) as.character(utils::packageVersion(p))),
                         c("ggplot2", "jsonlite", "ragg", "svglite", "systemfonts")))
  if (inherits(plot, "ggplot")) print(plot) else {
    grid::grid.newpage()
    grid::grid.draw(plot)
  }
  metadata$panel_bounds <- medpaper_panel_bounds(plot, length(panels))
  grDevices::dev.off()
  # Explicit objects and physical sizes avoid last-plot/device-size surprises.
  ggplot2::ggsave(paste0(output, ".pdf"), plot = plot, device = grDevices::cairo_pdf,
                 width = unname(widths[width]), height = height_mm, units = "mm", bg = "white")
  ggplot2::ggsave(paste0(output, ".png"), plot = plot, device = ragg::agg_png,
                 width = unname(widths[width]), height = height_mm, units = "mm", dpi = dpi, bg = "white")
  if (tiff) ggplot2::ggsave(paste0(output, ".tiff"), plot = plot, device = ragg::agg_tiff,
                 width = unname(widths[width]), height = height_mm, units = "mm", dpi = dpi,
                 compression = "lzw", bg = "white")
  jsonlite::write_json(metadata, paste0(output, ".rmeta.json"), auto_unbox = TRUE,
                       pretty = TRUE, null = "null", na = "null")
  invisible(metadata)
}
