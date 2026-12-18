"""Tiny plugin loader. A plugin is a module in plugins/ with NAME and adjust_totals()."""
import importlib.machinery
import importlib.util
import logging
import os
import sys

PLUGIN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugins")


def _load(module_name, spec):
    """Executes the plugin found by spec as module_name, like imp.load_module did."""
    plugin_spec = importlib.util.spec_from_file_location(
        module_name, spec.origin, submodule_search_locations=spec.submodule_search_locations
    )
    previous = sys.modules.get(module_name)
    module = previous if previous is not None else importlib.util.module_from_spec(plugin_spec)
    sys.modules[module_name] = module
    try:
        plugin_spec.loader.exec_module(module)
    except BaseException:
        if previous is None:
            sys.modules.pop(module_name, None)
        raise
    return module


def discover(names, plugin_dir=PLUGIN_DIR):
    loaded = []
    for name in names:
        spec = importlib.machinery.PathFinder.find_spec(name, [plugin_dir])
        if spec is None or spec.loader is None or not spec.has_location:
            logging.warning("plugin %s not found in %s", name, plugin_dir)
            continue
        loaded.append(_load("orders_plugin_" + name, spec))
    return loaded


def apply_totals(loaded, totals, customer):
    """Runs every plugin over the order totals, in the order they were enabled."""
    for module in loaded:
        totals = module.adjust_totals(dict(totals), customer)
    return totals


def names(loaded):
    return [m.NAME for m in loaded]
