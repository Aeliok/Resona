"""Test helper: the engine modules of Resona (app.py, rs_*.py) seen as one namespace, like the old single app.py.
Reading finds a name in the module that defines it; setting a name replaces it in every module that imported it."""
import importlib, sys, types
import testenv  # noqa: F401  (puts the sources on the path)
_MODS = [importlib.import_module(m) for m in ("rs_core", "rs_debug", "rs_settings", "rs_util", "rs_library", "rs_media",
                                              "rs_update", "rs_win", "rs_api", "app")]


class _Facade(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        for m in _MODS:
            if hasattr(m, name):
                return getattr(m, name)
        raise AttributeError(name)

    def __setattr__(self, name, value):
        hit = False
        for m in _MODS:
            if hasattr(m, name):
                setattr(m, name, value)
                hit = True
        if not hit:
            types.ModuleType.__setattr__(self, name, value)


sys.modules[__name__].__class__ = _Facade
