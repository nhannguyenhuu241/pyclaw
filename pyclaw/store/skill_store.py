"""Store interface re-export — SkillStore."""
try:
    from pyclaw.store.protocols import SkillStore
    __all__ = ["SkillStore"]
except ImportError:
    SkillStore = None
    __all__ = ["SkillStore"]
