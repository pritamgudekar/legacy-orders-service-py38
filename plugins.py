"""Tiny plugin loader. A plugin is a module in plugins/ with NAME and adjust_totals()."""
import imp
import logging
import os

PLUGIN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugins")


def discover(names, plugin_dir=PLUGIN_DIR):
    loaded = []
    for name in names:
        try:
            fileobj, path, description = imp.find_module(name, [plugin_dir])
        except ImportError:
            logging.warn("plugin %s not found in %s", name, plugin_dir)
            continue
        try:
            module = imp.load_module("orders_plugin_" + name, fileobj, path, description)
        finally:
            if fileobj:
                fileobj.close()
        loaded.append(module)
    return loaded


def apply_totals(loaded, totals, customer):
    """Runs every plugin over the order totals, in the order they were enabled."""
    for module in loaded:
        totals = module.adjust_totals(dict(totals), customer)
    return totals


def names(loaded):
    return [m.NAME for m in loaded]
