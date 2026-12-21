class ResponseDelegate(dynamic_proxy(RequestDelegate)):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self, *args):
        self.fn(*args)


class CancelListener(dynamic_proxy(jclass("android.content.DialogInterface$OnCancelListener"))):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def onCancel(self, dialog):
        self.fn()


class RunnableProxy(dynamic_proxy(Runnable)):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        self.fn()


class AlertCtorHook(MethodHook):
    def __init__(self, plugin):
        self.plugin = plugin

    def after_hooked_method(self, param):
        if not self.plugin._active:
            return

        self.plugin.current_alert = param.thisObject
        self.plugin.patched = set()


class EmojiHeaderHook(MethodHook):
    def __init__(self, plugin):
        self.plugin = plugin

    def after_hooked_method(self, param):
        if not self.plugin._active:
            return

        try:
            menu = read_field(param.thisObject, "optionsButton")
            if menu is not None:
                self.plugin.add_pack_action(menu, param.args[0])
        except Exception as e:
            self.plugin.log("emoji header menu error: " + str(e))


class MenuToggleHook(MethodHook):
    def __init__(self, plugin):
        self.plugin = plugin

    def before_hooked_method(self, param):
        if not self.plugin._active:
            return

        try:
            self.plugin.patch_alert_menu(param.thisObject)
        except Exception as e:
            self.plugin.log("alert menu patch error: " + str(e))


class ItemOptionsShowHook(MethodHook):
    def __init__(self, plugin):
        self.plugin = plugin

    def before_hooked_method(self, param):
        if not self.plugin._active:
            return

        try:
            self.plugin.patch_item_options(param.thisObject)
        except Exception as e:
            self.plugin.log("item options patch error: " + str(e))


class ShowSheetRunnableHook(MethodHook):
    def __init__(self, plugin):
        self.plugin = plugin

    def after_hooked_method(self, param):
        if not self.plugin._active:
            return

        try:
            viewer = jclass("org.telegram.ui.ContentPreviewViewer").getInstance()
            popup_window = get_private_field(viewer, "popupWindow")
            if popup_window:
                menu = popup_window.getContentView()
            else:
                menu = get_private_field(viewer, "popupLayout")

            document = get_private_field(viewer, "currentDocument")
            if menu and document:
                self.plugin.add_menu_items(menu, viewer, document)
        except Exception as e:
            self.plugin.log("menu hook error: " + str(e))


class LanguageChangeHook(MethodHook):
    def __init__(self, plugin):
        self.plugin = plugin

    def after_hooked_method(self, param):
        if not self.plugin._active:
            return

        run_on_ui_thread(self.plugin.refresh_language, 300)


CHAT_DOWNLOADS = {918275: "sticker", 918276: "gif", 918277: "emoji"}


def menu_position(values, groups, before, fallback):
    for group in groups:
        positions = [i for i, value in enumerate(values) if value in group]
        if positions:
            return positions[-1] + 1

    return next((i for i, value in enumerate(values) if value in before), fallback)


def menu_strings(keys):
    labels = set()
    for key in keys:
        try:
            labels.add(str(LocaleController.getString(getattr(R.string, key))))
        except Exception:
            pass

    return labels


def place_actions(views, pack=False):
    if not views:
        return

    parent = views[0].getParent()
    if parent is None:
        return

    start = parent.indexOfChild(views[0])
    if start < 0 or any(parent.indexOfChild(v) != start + i for i, v in enumerate(views)):
        return

    labels = []
    for i in range(start):
        try:
            labels.append(str(parent.getChildAt(i).getTextView().getText()))
        except Exception:
            labels.append("")

    if pack:
        groups = [menu_strings(("CopyLink",)), menu_strings(("StickersShare", "Share"))]
    else:
        groups = [
            menu_strings(("CopyEmojiPreview", "SaveToGallery", "SaveToGIFs")),
            menu_strings(("AddToFavorites", "DeleteFromFavorites")),
            menu_strings(("ViewPackPreview", "ViewEmojiSet")),
            menu_strings(
                (
                    "SendStickerPreview",
                    "SendEmojiPreview",
                    "SendGifPreview",
                    "SendWithoutSound",
                    "Schedule",
                    "AddACaption",
                )
            ),
        ]

    before = menu_strings(
        (
            "Delete",
            "DeleteSticker",
            "DeleteFromRecent",
            "RemoveFromRecent",
            "ImportStickersRemoveMenu",
            "EditSticker",
            "Refresh",
            "EditName",
        )
    )

    pos = menu_position(labels, groups, before, start)
    if pos >= start:
        return

    for i, view in enumerate(views):
        params = view.getLayoutParams()
        parent.removeView(view)

        try:
            parent.addView(view, pos + i, params)
        except Exception:
            parent.addView(view, params)
            raise


class FillChatMenuHook(MethodHook):
    def __init__(self, plugin):
        self.plugin = plugin

    def after_hooked_method(self, param):
        if not self.plugin._active:
            return

        if not self.plugin._direct_chat or len(param.args) != 4:
            return

        try:
            activity = param.thisObject
            msg = read_field(activity, "selectedObject")
            if msg is None or not msg.canForwardMessage():
                return

            chat = activity.getCurrentChat()
            if chat is not None and getattr(chat, "noforwards", False):
                return

            if getattr(msg, "isHiddenSensitive", lambda: False)() and not getattr(
                msg, "isMediaSpoilersRevealed", False
            ):
                return

            self.plugin.insert_chat_actions(msg, param.args[1], param.args[2], param.args[3])
        except Exception as e:
            self.plugin.log("chat placement: " + str(e))
            self.plugin._direct_chat = False
            self.plugin.sync_chat_actions()


class ChatActionHook(MethodHook):
    def __init__(self, plugin):
        self.plugin = plugin

    def before_hooked_method(self, param):
        if not self.plugin._active:
            return

        if len(param.args) != 1:
            return

        try:
            kind = CHAT_DOWNLOADS.get(int(param.args[0]))
            if not kind:
                return

            activity = param.thisObject
            msg = read_field(activity, "selectedObject")
            if msg is None:
                return

            ctx = {
                "message": msg,
                "chat": activity.getCurrentChat(),
                "user": activity.getCurrentUser(),
            }
            run_on_ui_thread(lambda: self.plugin.chat_action(ctx, kind), 100)
        except Exception as e:
            self.plugin.log("chat action: " + str(e))
