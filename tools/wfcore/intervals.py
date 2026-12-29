"""Compare observed classifications from real producers at each shared threshold."""
from decimal import Decimal, InvalidOperation
from .readiness import load
from .packagefreeze import _sha256, _safe_path

CONTRACT = "01_protocol/analysis_contract.json"


def expected(rule):
    """Generate independent reference cases at one measurable increment either side."""
    def number(value):
        try:
            d = Decimal(str(value))
        except InvalidOperation as exc:
            raise ValueError("Use a decimal threshold and positive measurement increment") from exc
        if not d.is_finite():
            raise ValueError("Non-finite clinical threshold")
        return d

    step = number(rule["step"])
    lo, hi = (number(rule[key]) if rule.get(key) is not None else None for key in ("lower", "upper"))
    if step <= 0 or (lo is None and hi is None) or (lo is not None and hi is not None and lo >= hi):
        raise ValueError("Check the ordered bounds and positive measurement step")
    if any(type(rule.get(k+"_closed")) is not bool for k in ("lower","upper") if rule.get(k) is not None):
        raise ValueError("Identify every open or closed endpoint")
    if "missing" not in rule or not (rule["missing"] is None or type(rule["missing"]) is bool):
        raise ValueError("Missing classification must be explicit true, false or null")
    probes = sorted({x + offset for x in (lo,hi) if x is not None for offset in (-step, Decimal(0), step)})
    return [(float(x), (lo is None or x > lo or x == lo and rule["lower_closed"]) and
                       (hi is None or x < hi or x == hi and rule["upper_closed"])) for x in probes] + [(None,rule["missing"])]


def check(project, plan, *, produced):
    if not isinstance(plan.get("interval_rules"),list) or not plan["interval_rules"]:
        raise ValueError("Declare actual interval rules or omit interval_rules if inapplicable")
    seen = set()
    documents = {}
    digest = _sha256(project/CONTRACT) if produced else None
    for rule in plan.get("interval_rules", []):
        key, outputs = rule["id"], rule["outputs"]
        if not key or key in seen or not isinstance(outputs, list) or not outputs or len(outputs)!=len(set(outputs)):
            raise ValueError("A shared interval needs a unique id and the actual consuming result files")
        seen.add(key)
        truth = expected(rule)
        for rel in outputs:
            canonical, _ = _safe_path(project, rel)
            if (canonical != rel or not rel.startswith("03_analysis/results/") or not rel.endswith(".json")
                    or rel.count("/") != 2):
                raise ValueError("Use actual result JSON for boundary checks")
            if not produced:
                continue
            if rel not in documents:
                documents[rel] = load(project,rel)
            result = documents[rel]
            if result.get("environment",{}).get("inputs",{}).get(CONTRACT,"").upper() != digest:
                raise ValueError(f"{key}: {rel} must consume the same current interval definitions")
            rows = result.get("boundary_probes",{}).get(key,[])
            if len(rows) != len(truth):
                raise ValueError(f"{key}: {rel} missing real boundary cases")
            for row, (value, inside) in zip(rows, truth):
                if (type(row.get("value")) is bool or row["value"] != value or row["inside"] is not inside):
                    raise ValueError(f"{key}: {rel} disagrees at {value}. Check precision, missingness and endpoint inclusion")
