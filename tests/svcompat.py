"""Test helper: the account modules (sv_*.py) seen as one namespace. Reading finds a name in the module that defines it;
setting a name replaces it in every module that imported it, so a patched function is used everywhere."""
import importlib, sys, types
import testenv  # noqa: F401  (puts the sources on the path)
_MODS = [importlib.import_module(m) for m in ("sv_base", "sv_browser", "sv_soundcloud", "sv_ytmusic", "sv_hub")]


def reload_all():
    """Back to the original functions (undoes what a test patched)."""
    for m in _MODS:
        importlib.reload(m)


class _Facade(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        for m in _MODS:
            if hasattr(m, name):
                return getattr(m, name)
        raise AttributeError(name)

    def __setattr__(self, name, value):
        for m in _MODS:
            if hasattr(m, name):
                setattr(m, name, value)


sys.modules[__name__].__class__ = _Facade
