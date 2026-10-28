"""Cocoa file-open events and Finder Services, installed on the main thread."""

_provider = None


def install(storage):
    global _provider
    if _provider is not None:
        return
    import objc
    from AppKit import NSURL, NSApplication, NSObject
    from webview.platforms.cocoa import BrowserView

    from forma_desktop.shell_intake import enqueue

    class FormaServiceProvider(NSObject):
        @objc.typedSelector(b"v@:@@o^@")
        def openForma_userData_error_(self, pasteboard, user_data, error):
            urls = pasteboard.readObjectsForClasses_options_([NSURL], {}) or []
            paths = [str(url.path()) for url in urls if url.isFileURL()]
            if not paths:
                paths = list(pasteboard.propertyListForType_("NSFilenamesPboardType") or [])
            enqueue(storage, paths, str(user_data or "open"))
            NSApplication.sharedApplication().activateIgnoringOtherApps_(True)

    def application_openFiles_(self, application, filenames):
        enqueue(storage, list(filenames))
        application.replyToOpenOrPrint_(0)
        application.activateIgnoringOtherApps_(True)

    objc.classAddMethods(BrowserView.AppDelegate, [objc.selector(application_openFiles_, signature=b"v@:@@")])
    _provider = FormaServiceProvider.alloc().init()
    NSApplication.sharedApplication().setServicesProvider_(_provider)
