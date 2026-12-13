"""Keep the editable author version and the actual upload inventory synchronized."""
from . import journalcontext as jc, journalportal as portal
from .state import State,version_tuple


def require_current(project):
    if not jc.enabled(project):
        return
    status = portal.delivery_status(project, uploads_only=True)
    if status["status"] == "not_prepared":
        state = State(project)
        if not state.exists() or version_tuple(str(state.load().data.get("engine_pin","0"))) < (1,35,0):
            return  # A legacy bundle without a named author copy has no competing edits.
        raise ValueError("Present the actual author copy first with journal.py deliver")
    if status["status"] != "current":
        details=", ".join(status.get("copy_problems",[])[:5])
        raise ValueError(f"Author delivery {status['directory']} differs from the managed uploads ({status['status']}) {details}. "
                         "Inspect and reconcile edits, then run journal.py deliver and present the updated version.")
    if status.get("office_lock_count"):
        raise ValueError("Save and close the author working files before confirming the package")
