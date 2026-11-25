def classFactory(iface):  # noqa: N802
    from .plugin import NspdLayersPlugin

    return NspdLayersPlugin(iface)
