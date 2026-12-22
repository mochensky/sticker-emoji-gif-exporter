class EmojiExporterPlugin(BasePlugin):
    def install_chat_hooks(self):
        try:
            cls = find_class("org.telegram.ui.ChatActivity").getClass()
            clicks = self.track_hooks(
                self.hook_all_methods(cls, "processSelectedOption", ChatActionHook(self))
            )
            if clicks and self.track_hooks(
                self.hook_all_methods(cls, "fillMessageMenu", FillChatMenuHook(self))
            ):
                return True
        except Exception as e:
            self.log("direct chat menu unavailable: " + str(e))

        return False

    def insert_chat_actions(self, msg, icons, items, options):
        size = options.size()
        if not size or items.size() != size or icons.size() != size:
            return

        values = [int(options.get(i)) for i in range(size)]
        if any(value in CHAT_DOWNLOADS for value in values):
            return

        actions = []
        emoji_doc = message_emoji(msg)
        ids_in_text = message_emoji_ids(msg)

        if (
            emoji_doc is None
            and not getattr(msg, "emojiAnimatedStickerId", None)
            and msg.getDocument() is not None
        ):
            if msg.isSticker() or msg.isAnimatedSticker() or msg.isVideoSticker():
                actions.append(918275)
            elif msg.isGif():
                actions.append(918276)

        if emoji_doc is not None or ids_in_text:
            actions.append(918277)

        if actions == [918276, 918277]:
            actions.reverse()

        actions = [a for a in actions if self.get_setting("menu_chat_" + CHAT_DOWNLOADS[a], True)]
        if not actions:
            return

        chat = jclass("org.telegram.ui.ChatActivity")

        def ids(*names):
            return {int(getattr(chat, "OPTION_" + name, -1)) for name in names} - {-1}

        copy = ids("COPY", "COPY_PHOTO")
        save = ids("SAVE_TO_GALLERY", "SAVE_TO_GALLERY2", "SAVE_TO_DOWNLOADS_OR_MUSIC")
        favorite = ids(
            "ADD_STICKER_TO_FAVORITES",
            "DELETE_STICKER_FROM_FAVORITES",
            "ADD_TO_GIFS",
            "ADD_TO_STICKERS_OR_MASKS",
        )
        groups = [copy, save] if actions == [918277] else [save, favorite, copy]
        groups.extend((ids("COPY_LINK"), ids("REPLY")))
        pos = (
            size
            if int(self.get_setting("menu_position", 0)) == 1
            else menu_position(
                values, groups, ids("FORWARD", "SHARE", "DELETE", "REPORT_CHAT"), min(1, size)
            )
        )

        labels = strings()
        Integer = jclass("java.lang.Integer")
        added = []

        try:
            for n, action in enumerate(actions):
                row = (
                    Integer(icon("msg_download")),
                    labels["download_" + CHAT_DOWNLOADS[action]],
                    Integer(action),
                )

                for array, value in zip((icons, items, options), row):
                    array.add(pos + n, value)
                    added.append((array, pos + n))
        except Exception:
            for array, index in reversed(added):
                array.subList(index, index + 1).clear()

            raise

    def position_actions(self, views, pack=False):
        try:
            weak = jclass("java.lang.ref.WeakReference")
            self._views = [ref for ref in self._views if ref.get() is not None]
            self._views.extend(weak(view) for view in views)
            if int(self.get_setting("menu_position", 0)) == 0:
                place_actions(views, pack)
        except Exception as e:
            self.log("menu placement: " + str(e))

    def register_chat_actions(self):
        from base_plugin import MenuItemData, MenuItemType

        for item in getattr(self, "_chat_items", []):
            self.remove_menu_item(item)

        self._chat_items = []
        labels = strings()
        allowed = "message != null && message.messageOwner != null && message.canForwardMessage()"
        sticker = "(message.isSticker() || message.isAnimatedSticker() || message.isVideoSticker())"
        large = "(message.isAnimatedEmoji() || message.isAnimatedEmoji(message.getDocument()))"
        media = allowed + " && message.getDocument() != null && !" + large
        emoji = (
            "if (" + allowed + ") { if (" + large + ") { return true; } "
            "if (message.messageOwner.entities != null) { foreach (entity : message.messageOwner.entities) { "
            "if (entity.getClass().getSimpleName() == 'TL_messageEntityCustomEmoji') { return true; } } } } return false;"
        )

        rules = [
            ("sticker", media + " && " + sticker),
            ("emoji", emoji),
            ("gif", media + " && message.isGif() && !" + sticker),
        ]

        for kind, condition in rules:
            if not self.get_setting("menu_chat_" + kind, True):
                continue

            item = self.add_menu_item(
                MenuItemData(
                    menu_type=MenuItemType.MESSAGE_CONTEXT_MENU,
                    text=labels["download_" + kind],
                    icon="msg_download",
                    condition=condition,
                    on_click=lambda ctx, mode=kind: self.chat_action(ctx, mode),
                )
            )

            if item:
                self._chat_items.append(item)

    def chat_action(self, ctx, kind):
        if not self._active:
            return

        try:
            msg = ctx.get("message")
            if msg is None or not msg.canForwardMessage():
                return

            account = int(msg.currentAccount)
            chat = ctx.get("chat")
            user = ctx.get("user")

            if chat is not None and getattr(chat, "noforwards", False):
                return

            title = getattr(chat, "title", None)
            if not title and user is not None:
                title = " ".join(
                    str(getattr(user, k, "") or "") for k in ("first_name", "last_name")
                ).strip()

            title = safe_name(
                safe_name(title, str(msg.getDialogId()))
                .encode("utf-8")[:180]
                .decode("utf-8", "ignore"),
                str(msg.getDialogId()),
            )

            mid = str(msg.getId())
            date = time.strftime("%Y-%m-%d", time.localtime(int(msg.messageOwner.date)))
            folders = [
                title + " (" + mid + ")",
                title,
                date + " (" + mid + ")",
                str(msg.getDialogId()) + "_" + mid,
            ]
            folder = folders[int(self.get_setting("chat_folder_fmt", 0))]

            if kind == "emoji":
                ids = message_emoji_ids(msg)
                if not ids and message_emoji(msg) is None:
                    return

                self.start_collection(kind, folder, account, msg, ids)
            else:
                self.start_collection(kind, folder, account, msg)
        except Exception as e:
            self.export_error(e)

    def start_collection(self, kind, folder, account=None, msg=None, ids=None):
        if not self._active:
            return

        if self.busy:
            self.show_always(strings()["busy"])
            return

        self.busy = True
        self.cancelled = False
        progress = None

        try:
            self._account = int(
                UserConfig.selectedAccount if account is None else account
            )
            progress = self.progress_open(
                single=True, defer=msg is not None and len(ids or []) <= 1
            )
            threading.Thread(
                target=self.run_collection, args=(kind, folder, msg, ids, progress), daemon=True
            ).start()
        except Exception as e:
            self._account = None
            self.progress_close(progress)
            self.busy = False
            self.export_error(e)

    def request_documents(self, request, field):
        ready = threading.Event()
        box = []

        def receive(response, error=None, *_):
            box.append((response, error))
            ready.set()

        manager = ConnectionsManager.getInstance(self._account)
        token = manager.sendRequest(request, ResponseDelegate(receive))
        limit = time.monotonic() + 35

        while not ready.wait(0.2):
            if self.cancelled or time.monotonic() >= limit:
                manager.cancelRequest(token, True)
                if self.cancelled:
                    raise InterruptedError()

                raise TimeoutError("Telegram API timeout")

        response, error = box[0]
        if error is not None or response is None:
            raise RuntimeError(str(getattr(error, "text", None) or strings()["error"]))

        return list(java_items(getattr(response, field)))

    def collection_docs(self, kind, msg, ids):
        if kind in ("favorites", "saved_gifs"):
            fav = kind == "favorites"
            req = TLRPC.TL_messages_getFavedStickers() if fav else TLRPC.TL_messages_getSavedGifs()
            req.hash = 0

            return self.request_documents(req, "stickers" if fav else "gifs")

        if kind == "recent":
            media = MediaDataController.getInstance(self._account)
            return list(java_items(media.getRecentStickers(MediaDataController.TYPE_IMAGE)))

        if kind != "emoji":
            return [msg.getDocument()]

        local = message_emoji(msg)
        if local is not None and (not ids or ids == [int(local.id)]):
            return [local]

        wanted = list(dict.fromkeys(ids))
        found = {}
        for offset in range(0, len(wanted), 100):
            if self.cancelled:
                raise InterruptedError()

            req = TLRPC.TL_messages_getCustomEmojiDocuments()
            for doc_id in wanted[offset : offset + 100]:
                req.document_id.add(jclass("java.lang.Long")(str(doc_id)))

            for doc in self.request_documents(req, "objects"):
                found[int(doc.id)] = doc

        return [found.get(i) for i in ids]

    def run_collection(self, kind, folder, msg, ids, progress):
        try:
            t = strings()
            docs = self.collection_docs(kind, msg, ids)
            if self.cancelled:
                return

            if not docs:
                self.show_always(t["empty"])
                return

            total = len(docs)
            multi = total > 1 or msg is None
            seen = set() if self.get_setting("skip_duplicates", False) else None

            if multi and progress is None:
                ids_to_save = [int(doc.id) for doc in docs if doc is not None]
                count = len(set(ids_to_save)) if seen is not None else len(ids_to_save)
                self.notify_start(progress, count)

            saved = skipped = 0
            first_error = None
            if multi and progress is not None:
                progress["batch"] = folder
                self.progress_update(progress, 0, total)

            for i, doc in enumerate(docs, 1):
                if self.cancelled:
                    return

                try:
                    if doc is None:
                        raise ValueError(t["error"])

                    parent = msg if msg is not None else PARENTS[kind]
                    if multi and progress is not None:
                        progress["item"] = (i, total)

                    result = self.export_doc(
                        doc,
                        parent,
                        i if multi else 0,
                        folder,
                        progress=progress,
                        seen=seen,
                        as_emoji=kind == "emoji",
                    )

                    if result == "skipped":
                        skipped += 1
                    elif result:
                        saved += 1
                except Exception as e:
                    first_error = first_error or str(e)
                    self.log("collection: " + str(e))

                if multi and progress is not None:
                    self.progress_update(progress, i, total)

            if self.cancelled:
                return

            if not saved and not skipped:
                self.export_error(first_error or t["error"])
                return

            if not multi:
                self.single_update(progress, 2, 100)

            location = self.base_folder() + "/" + folder
            summary = t["saved"] % location
            if multi:
                summary += " | %d/%d" % (saved, total)

            if skipped:
                summary += " | %s %d" % (t["skipped"], skipped)

            self.notify_saved(summary, location)
            if first_error and saved + skipped < total:
                self.export_error(first_error)
        except InterruptedError:
            pass
        except Exception as e:
            if not self.cancelled:
                self.export_error(e)
        finally:
            self._account = None
            self.progress_close(progress)
            self.busy = False

    def sync_chat_actions(self):
        if not self._active:
            return

        if self._direct_chat:
            return

        try:
            self.register_chat_actions()
        except Exception as e:
            self.log("chat menu: " + str(e))

    def refresh_language(self):
        if not self._active:
            return

        try:
            language = telegram_language()
            if language != getattr(self, "_chat_language", None):
                self._chat_language = language
                self.sync_chat_actions()

            if self.get_setting("_settings_language", "") != language:
                self.set_setting("_settings_language", language, reload_settings=True)
        except Exception as e:
            self.log("language refresh failed: " + str(e))

    def track_hooks(self, handles):
        if handles:
            self._hooks.extend(handles if isinstance(handles, (tuple, list)) else [handles])
        return handles

    def on_plugin_unload(self):
        self._active = False
        self.cancelled = True
        self.current_alert = None
        self.patched.clear()
        self.progress_close(self._progress)

        for handle in reversed(self._hooks):
            try:
                self.unhook_method(handle)
            except Exception as error:
                self.log("Unhook: " + str(error))
        self._hooks.clear()

        for item in self._chat_items:
            try:
                self.remove_menu_item(item)
            except Exception as error:
                self.log("Remove menu: " + str(error))
        self._chat_items.clear()

        refs, self._views = self._views, []

        def clean_views():
            for ref in refs:
                try:
                    view = ref.get()
                    if view is None:
                        continue
                    view.setVisibility(8)
                    view.setOnClickListener(None)
                    parent = view.getParent()
                    if parent is not None:
                        parent.removeView(view)
                except Exception as error:
                    self.log("Remove view: " + str(error))

        run_on_ui_thread(clean_views)

    def on_plugin_load(self):
        self._active = True
        self._hooks = []
        self._views = []
        self._chat_items = []
        self._progress = None
        self.busy = False
        self.cancelled = False
        self._account = None
        self._override = None
        self._saved_root = None
        self._found_root = "Download"
        self._direct_chat = False
        self._direct_chat = self.install_chat_hooks()
        self._chat_language = telegram_language()
        self.sync_chat_actions()
        self.current_alert = None
        self.patched = set()

        try:
            viewer = jclass("org.telegram.ui.ContentPreviewViewer").getInstance()
            runnable = read_field(viewer, "showSheetRunnable")
            method = runnable.getClass().getDeclaredMethod("run")
            self.track_hooks(self.hook_method(method, ShowSheetRunnableHook(self)))
        except Exception as e:
            self.log("preview menu unavailable: " + str(e))

        self.install_alert_hooks()

        try:
            self.track_hooks(
                self.hook_all_methods(
                    find_class("org.telegram.messenger.LocaleController"),
                    "applyLanguage",
                    LanguageChangeHook(self),
                )
            )
        except Exception as e:
            self.log("language hook unavailable: " + str(e))

        run_on_ui_thread(self.refresh_language, 300)

    def install_alert_hooks(self):
        try:
            header = jclass("org.telegram.ui.Components.EmojiPacksAlert$EmojiPackHeader")
            self.track_hooks(self.hook_all_constructors(header.getClass(), EmojiHeaderHook(self)))
        except Exception as e:
            self.log("emoji header hook unavailable: " + str(e))

        for name in (
            "org.telegram.ui.Components.StickersAlert",
            "org.telegram.ui.Components.EmojiPacksAlert",
        ):
            try:
                self.track_hooks(self.hook_all_constructors(find_class(name), AlertCtorHook(self)))
            except Exception as e:
                self.log("alert hook unavailable %s: %s" % (name, e))

        try:
            item = find_class("org.telegram.ui.ActionBar.ActionBarMenuItem")
            self.track_hooks(self.hook_all_methods(item, "toggleSubMenu", MenuToggleHook(self)))
        except Exception as e:
            self.log("menu toggle hook unavailable: " + str(e))

        try:
            options = find_class("org.telegram.ui.Components.ItemOptions")
            self.track_hooks(self.hook_all_methods(options, "show", ItemOptionsShowHook(self)))
        except Exception as e:
            self.log("item options hook unavailable: " + str(e))

    def alert_bulletins(self):
        alert = self.live_alert()
        container = read_field(alert, "containerView") if alert is not None else None
        if container is None:
            return None

        frame = cast(jclass("android.widget.FrameLayout"), container)
        provider = read_field(alert, "resourcesProvider")
        resources = cast(jclass("org.telegram.ui.ActionBar.Theme$ResourcesProvider"), provider)
        return jclass("org.telegram.ui.Components.BulletinFactory").of(frame, resources)

    def show_bulletin(self, text, error=False):
        def run():
            try:
                factory = self.alert_bulletins()
                if factory is not None:
                    icon_id = R.raw.error if error else R.raw.info
                    factory.createSimpleBulletin(icon_id, text).show()
                    return
            except Exception as e:
                self.log("alert bulletin failed: " + str(e))

            (BulletinHelper.show_error if error else BulletinHelper.show_info)(text)

        run_on_ui_thread(run)

    def show(self, text):
        if self.get_setting("notify", True):
            self.show_bulletin(text)

    def show_always(self, text):
        self.show_bulletin(text)

    def show_error(self, text):
        self.show_bulletin(text, True)

    def notify_start(self, progress, count, title=""):
        if (
            progress is not None
            or self.cancelled
            or count <= 0
            or self.get_setting("progress_dlg", True)
        ):
            return

        lang = telegram_language()
        t = STRINGS.get(lang, STRINGS["en"])
        form = 0 if count == 1 else 2

        if lang == "ru" and count % 100 not in (11, 12, 13, 14):
            if count % 10 == 1:
                form = 0
            elif count % 10 in (2, 3, 4):
                form = 1

        text = t["started"].format(count=count, unit=t["units"][form], stage=t["stages"][0])
        self.show(text + (" | " + title if title else ""))

    def progress_open(self, alert=None, single=False, defer=False):
        stages = strings()["stages"] if single else None
        loading = stages[0] + "…" if single else strings()["loading"]
        if not self.get_setting("progress_dlg", True):
            return None

        holder = {"stages": stages}
        self._progress = holder

        def cancel():
            if not holder.get("closed"):
                self.on_cancel()

        def run():
            if not self._active or holder.get("closed"):
                return

            try:
                context = alert.getContext() if alert is not None else None
                if context is None:
                    fragment = get_last_fragment()
                    context = fragment.getParentActivity() or fragment.getContext()

                TelegramDialog = jclass("org.telegram.ui.ActionBar.AlertDialog")
                dialog = TelegramDialog(context, getattr(TelegramDialog, "ALERT_TYPE_LOADING", 2))
                dialog.setProgress(0)
                dialog.setMessage(loading)
                dialog.setCancelable(True)
                dialog.setCanceledOnTouchOutside(False)
                dialog.setOnCancelListener(CancelListener(cancel))

                try:
                    dialog.setNegativeButton(LocaleController.getString(R.string.Cancel), None)
                except Exception as e:
                    self.log("progress cancel button: " + str(e))

                dialog.show()
                holder["dialog"] = dialog
            except Exception as e:
                self.log("progress dialog failed: " + str(e))
                self.show(loading)

        if defer:
            holder["open"] = run
        else:
            run_on_ui_thread(run)

        return holder

    def start_conversion(self, progress):
        if progress is None:
            self.notify_start(None, 1)
        elif not self.cancelled and not progress.get("closed"):
            show = progress.pop("open", None)
            if show:
                run_on_ui_thread(show)

    def single_update(self, holder, stage, percent, suffix=""):
        if holder is None or self.cancelled or holder.get("item") or "open" in holder:
            return

        percent = min(100, max(holder.get("percent", 0), int(percent)))
        now = time.monotonic()
        if holder.get("stage") == stage and percent < 100 and now - holder["last"] < 0.12:
            return

        holder.update(stage=stage, percent=percent, last=now)
        text = holder["stages"][stage] + suffix

        def run():
            dialog = holder.get("dialog")
            if dialog is not None and not self.cancelled:
                try:
                    dialog.setMessage(text)
                    dialog.setProgress(percent)
                except Exception as e:
                    self.log("single progress: " + str(e))

        run_on_ui_thread(run)

    def on_cancel(self):
        self.log("export cancelled by user")
        self.cancelled = True

    def progress_update(self, holder, done, total):
        def run():
            if self.cancelled:
                return

            message = (
                ("%s | %d/%d" % (holder["batch"], done, total))
                if holder.get("batch")
                else strings()["progress"] % (done, total)
            )

            dialog = holder.get("dialog")
            if dialog is not None:
                try:
                    dialog.setMessage(message)
                    dialog.setProgress(int(done * 100 / max(total, 1)))
                    return
                except Exception as e:
                    self.log("progress update failed: " + str(e))

            if done == 0 or done == 1 or done % PROGRESS_EVERY == 0:
                self.show(message)

        run_on_ui_thread(run)

    def progress_close(self, holder):
        if holder is None:
            return

        if self._progress is holder:
            self._progress = None
        holder["closed"] = True

        def run():
            dialog = holder.pop("dialog", None)
            if dialog is not None:
                try:
                    dialog.dismiss()
                except Exception as e:
                    self.log("progress close failed: " + str(e))

        run_on_ui_thread(run)

    def open_folder(self, relative, root="Download"):
        context = ApplicationLoader.applicationContext

        try:
            uri_class = jclass("android.net.Uri")
            doc_id = "primary:" + root + "/" + relative
            uri = uri_class.parse(
                "content://com.android.externalstorage.documents/document/"
                + uri_class.encode(doc_id)
            )

            intent = Intent(Intent.ACTION_VIEW)
            intent.setDataAndType(uri, "vnd.android.document/directory")
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)

            return
        except Exception as e:
            self.log("open folder failed, trying Downloads: " + str(e))

        try:
            intent = Intent("android.intent.action.VIEW_DOWNLOADS")
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)
        except Exception as e:
            self.log("open Downloads failed: " + str(e))

    def notify_saved(self, text, relative, location=None):
        if not self.get_setting("notify", True):
            return

        root = self._saved_root or "Download"
        shown = "Downloads/" if root == "Download" else root + "/"
        text = text.replace("Downloads/", shown)

        def run():
            try:
                factory = self.alert_bulletins()
                if factory is None:
                    factory = jclass("org.telegram.ui.Components.BulletinFactory").of(
                        get_last_fragment()
                    )

                path = shown + (location or relative)
                action = RunnableProxy(lambda: self.open_folder(relative, root))

                tagged = text.replace(path, "**" + path + "**", 1)
                linked = AndroidUtilities.replaceSingleTag(tagged, action)
                bulletin = factory.createSimpleBulletin(R.raw.ic_download, linked, 4, 5000)
                view = bulletin.getLayout().textView
                view.setMovementMethod(
                    jclass("android.text.method.LinkMovementMethod").getInstance()
                )
                bulletin.show()
            except Exception as e:
                self.log("linked bulletin failed: " + str(e))
                BulletinHelper.show_success(text)

        run_on_ui_thread(run)

    def add_menu_items(self, menu, viewer, document):
        content = read_field(viewer, "currentContentType")
        kind = {0: "sticker", 1: "gif", 2: "emoji", 3: "sticker"}.get(
            int(content) if content is not None else -1
        )

        if kind is None:
            if MessageObject.isAnimatedEmoji(document):
                kind = "emoji"
            else:
                kind = "gif" if kind_of(document) in ("gif", "video") else "sticker"

        if not self.get_setting("menu_preview_" + kind, True):
            return

        t = strings()
        provider = get_private_field(viewer, "resourcesProvider")

        views = []

        def add(icon_id, text, action):
            item = ActionBarMenuItem.addItem(menu, icon_id, text, False, provider)
            item.setOnClickListener(OnClickListener(lambda *_: action()))
            views.append(item)

        add(icon("msg_download"), t["dl"], lambda: self.on_download(viewer, document))
        if self.get_setting("menu_as", True):
            add(
                icon("msg_customize", "msg_settings", "msg_download"),
                t["dl_as"],
                lambda: self.on_download_as(viewer, document),
            )

        try:
            input_set = MessageObject.getInputStickerSet(document)
        except Exception:
            input_set = None

        if valid_input_set(input_set):
            add(
                icon("msg_stickers", "msg_download"),
                t["dl_pack"],
                lambda: self.on_download_pack(viewer, document, input_set),
            )

        if self.get_setting("copy_id", True):
            add(icon("msg_copy"), t["copy_id_item"], lambda: self.on_copy_id(viewer, document))

        self.position_actions(views)
        if self.get_setting("hide_native", True):
            self.hide_native_save(views)

    def hide_native_save(self, views):
        labels = menu_strings(("SaveToGallery",))
        parent = views[0].getParent()
        for i in range(parent.getChildCount()):
            child = parent.getChildAt(i)
            try:
                if str(child.getTextView().getText()) in labels:
                    child.setVisibility(8)
            except Exception:
                continue

    def dismiss_popup(self, viewer):
        try:
            method = viewer.getClass().getDeclaredMethod("dismissPopupWindow")
            method.setAccessible(True)
            method.invoke(viewer)
        except Exception as e:
            self.log("dismiss error: " + str(e))

    def on_copy_id(self, viewer, document):
        if not self._active:
            return

        AndroidUtilities.addToClipboard(str(document.id))
        BulletinHelper.show_copied_to_clipboard()
        self.dismiss_popup(viewer)

    def export_choices(self, document, account):
        kind = kind_of(document)
        path = get_file_loader(account).getPathToAttach(document, True)
        source = None
        if path and path.exists() and path.length() > 0:
            source = str(path.getAbsolutePath())

        still = kind in ("webp", "png")
        if source and kind in ("tgs", "webm", "webp", "png"):
            actual, animated = image_container(source)
            kind = actual or kind
            if actual in ("webp", "png"):
                if animated:
                    return []

                still = True
            else:
                try:
                    still = is_motionless(source, kind, lambda: not self._active)
                except Exception as e:
                    self.log("motion check: " + str(e))

        if not still:
            key = "gif" if kind == "video" else kind
            return [(name, {key: fmt}) for fmt, name in format_names(key).items()]

        images = {fmt: name for fmt, name in format_names("image").items() if fmt}
        if kind == "tgs":
            names = {"tgs": "TGS", "json": "JSON", **images}
            return [(name, {"tgs": fmt, "still": fmt}) for fmt, name in names.items()]

        if kind == "webm":
            choices = [("WebM", {"webm": "webm"})]
            return choices + [
                (name, {"webm": fmt, "image": fmt}) for fmt, name in images.items()
            ]

        names = {kind: images[kind], **images}
        return [(name, {"image": fmt}) for fmt, name in names.items()]

    def on_download_as(self, viewer, document):
        if not self._active:
            return

        account = int(UserConfig.selectedAccount)
        self.dismiss_popup(viewer)

        def show(choices):
            if not self._active:
                return

            if not choices:
                self.on_download(viewer, document)
                return

            from ui.alert import AlertDialogBuilder

            try:
                dialog = AlertDialogBuilder(get_last_fragment().getParentActivity())
                dialog.set_title(strings()["dl_as"])
                dialog.set_items(
                    [name for name, _ in choices],
                    lambda _, which: self.on_download(viewer, document, choices[int(which)][1]),
                )
                dialog.show()
            except Exception as e:
                self.export_error(e)

        def prepare():
            try:
                choices = self.export_choices(document, account)
                run_on_ui_thread(lambda: show(choices), 200)
            except Exception as e:
                self.export_error(e)

        threading.Thread(target=prepare, daemon=True).start()

    def on_download(self, viewer, document, override=None):
        if not self._active:
            return

        self.dismiss_popup(viewer)
        if self.busy:
            self.show_always(strings()["busy"])
            return

        self.busy = True
        self.cancelled = False
        progress = None

        try:
            self._account = int(UserConfig.selectedAccount)
            self._override = override
            progress = self.progress_open(single=True, defer=True)
            threading.Thread(target=self.run_single, args=(document, progress), daemon=True).start()
        except Exception as e:
            self._account = self._override = None
            self.progress_close(progress)
            self.busy = False
            self.export_error(e)

    def on_download_pack(self, viewer, document, input_set):
        if not self._active:
            return

        self.dismiss_popup(viewer)
        if self.busy:
            self.show_always(strings()["busy"])
            return

        self.busy = True
        self.cancelled = False
        self.begin_export([], [input_set])

    def live_alert(self):
        ref = self.current_alert
        if ref is None:
            return None

        try:
            alert = ref.get()
            if alert is None:
                return None

            return alert if alert.isShowing() else None
        except Exception:
            return None

    def menu_in_alert(self, menu, alert):
        container = read_field(alert, "containerView")
        if container is None:
            return True

        parent = menu.getParent()
        for _ in range(40):
            if parent is None:
                return False

            try:
                if parent.equals(container):
                    return True

                parent = parent.getParent()
            except Exception:
                return False

        return False

    def patch_alert_menu(self, menu):
        alert = self.live_alert()
        if alert is None:
            return

        if not self.menu_in_alert(menu, alert):
            return

        delegate = read_field(menu, "subMenuDelegate")
        if delegate is None:
            self.add_pack_action(menu, alert)
            return

        popup = read_field(menu, "popupWindow")
        if popup is not None and popup.isShowing():
            return

        def add():
            try:
                self.add_pack_action(menu, alert)
            except Exception as e:
                self.log("alert menu patch error: " + str(e))

        menu.setSubMenuDelegate(SubMenuDelegate(menu, delegate, add))

    def pack_menu_enabled(self, alert):
        emoji = "EmojiPacksAlert" in str(alert.getClass().getName())
        if not emoji:
            pack = read_field(alert, "stickerSet")
            info = getattr(pack, "set", None)
            emoji = (
                bool(info.emojis) if info is not None else bool(read_field(alert, "probablyEmojis"))
            )

        return self.get_setting("menu_pack_emoji" if emoji else "menu_pack_sticker", True)

    def add_pack_action(self, menu, alert):
        if not self.pack_menu_enabled(alert):
            return

        layout = read_field(menu, "popupLayout")
        if layout is not None and layout.findViewWithTag(jint(ALERT_MENU_ID)) is not None:
            return

        weak = jclass("java.lang.ref.WeakReference")
        menu_ref, alert_ref = weak(menu), weak(alert)

        def add(item_id, icon_id, text, action):
            def click(*_):
                try:
                    menu_ref.get().closeSubMenu()
                except Exception:
                    pass

                target = alert_ref.get()
                if target is not None:
                    action(target)

            item = menu.addSubItem(item_id, icon_id, text)
            item.setOnClickListener(OnClickListener(click))
            return item

        t = strings()
        items = [add(ALERT_MENU_ID, icon("msg_download"), t["dl_pack"], self.on_alert_download)]
        if self.get_setting("menu_pick", True):
            select = icon("msg_select", "msg_download")
            items.append(add(ALERT_PICK_ID, select, t["pick"], self.on_alert_pick))

        self.position_actions(items, True)
        self.log("pack menu item added (ActionBarMenuItem)")

    def layout_texts(self, options):
        layout = read_field(options, "layout") or read_field(options, "lastLayout")
        if layout is None:
            return None

        texts = []
        linear = layout.getItemsLinearLayout()
        for i in range(linear.getChildCount()):
            try:
                texts.append(str(linear.getChildAt(i).getTextView().getText()))
            except Exception:
                pass

        return texts

    def patch_item_options(self, options):
        alert = self.live_alert()
        if alert is None or not self.pack_menu_enabled(alert):
            return

        key = ("options", int(jclass("java.lang.System").identityHashCode(options)))
        if key in self.patched:
            return

        try:
            texts = self.layout_texts(options)
        except Exception:
            texts = None

        link_id = getattr(R.string, "CopyLink", 0)
        if texts and link_id and LocaleController.getString(link_id) not in texts:
            return

        self.patched.add(key)
        t = strings()
        actions = [(icon("msg_download"), t["dl_pack"], self.on_alert_download)]
        if self.get_setting("menu_pick", True):
            actions.append((icon("msg_select", "msg_download"), t["pick"], self.on_alert_pick))

        alert_ref = jclass("java.lang.ref.WeakReference")(alert)

        def launch(action):
            target = alert_ref.get()
            if target is not None:
                action(target)

        for icon_id, text, action in actions:
            options.add(icon_id, text, RunnableProxy(lambda run=action: launch(run)))

        try:
            layout = read_field(options, "lastLayout") or read_field(options, "layout")
            linear = layout.getItemsLinearLayout()
            count = linear.getChildCount()
            items = [linear.getChildAt(count - n) for n in range(len(actions), 0, -1)]

            if str(items[0].getTextView().getText()) == t["dl_pack"]:
                self.position_actions(items, True)
        except Exception as e:
            self.log("pack placement: " + str(e))

        self.log("pack menu item added (ItemOptions)")

    def collect_packs(self, root):
        sets, inputs = [], []
        system = jclass("java.lang.System")
        modifier = jclass("java.lang.reflect.Modifier")
        seen = set()
        skip = ("View", "Adapter", "Layout", "Drawable", "Fragment", "Theme", "Cell", "Window")

        def classify(value, depth):
            if value is None:
                return

            name = str(value.getClass().getName())
            if name.endswith("TL_messages_stickerSet"):
                sets.append(value)
                return

            if "InputStickerSet" in name:
                if "Empty" not in name:
                    inputs.append(value)

                return

            if "List" in name:
                for i in range(min(int(value.size()), 100)):
                    classify(value.get(i), depth + 1)

                return

            if depth < 2 and name.startswith("org.telegram") and not any(k in name for k in skip):
                key = int(system.identityHashCode(value))
                if key not in seen:
                    seen.add(key)
                    scan(value, depth + 1)

        def scan(obj, depth):
            cls = obj.getClass()
            while cls is not None and str(cls.getName()).startswith("org.telegram"):
                for field in cls.getDeclaredFields():
                    try:
                        if modifier.isStatic(field.getModifiers()):
                            continue

                        field.setAccessible(True)
                        classify(field.get(obj), depth)
                    except Exception:
                        pass

                cls = cls.getSuperclass()

        scan(root, 0)

        unique_sets, ids = [], set()
        for pack in sets:
            try:
                pid = int(pack.set.id)
            except Exception:
                pid = id(pack)

            if pid not in ids:
                ids.add(pid)
                unique_sets.append(pack)

        return unique_sets, inputs

    def alert_packs(self, alert):
        try:
            sets, inputs = self.collect_packs(alert)
        except Exception as e:
            self.log("collect packs failed: " + str(e))
            sets, inputs = [], []

        self.log("found packs: %d loaded, %d by id" % (len(sets), len(inputs)))
        return sets, inputs

    def start_packs(self, sets, inputs, alert=None, picked=None):
        if not self._active:
            return

        if self.busy:
            self.show_always(strings()["busy"])
            return

        if not sets and not inputs:
            self.show_error(strings()["no_pack"])
            return

        self.busy = True
        self.cancelled = False
        self.begin_export(sets, inputs, alert, picked)

    def on_alert_download(self, alert):
        self.start_packs(*self.alert_packs(alert), alert)

    def on_alert_pick(self, alert):
        if not self._active:
            return

        if self.busy:
            self.show_always(strings()["busy"])
            return

        sets, inputs = self.alert_packs(alert)
        self.busy = True
        self.cancelled = False
        self._account = int(UserConfig.selectedAccount)

        def load():
            packs = []
            try:
                packs = self.resolve_packs(sets, inputs)[0]
            except Exception as e:
                self.log("pack picker: " + str(e))
            finally:
                self._account = None
                self.busy = False

            if packs:
                run_on_ui_thread(lambda: self.show_picker(packs))
            else:
                self.show_error(strings()["no_pack"])

        threading.Thread(target=load, daemon=True).start()

    def show_picker(self, packs):
        if not self._active:
            return

        from ui.alert import AlertDialogBuilder

        try:
            activity = get_last_fragment().getParentActivity()
            dp = AndroidUtilities.dp
            items = [(pack, i) for pack in packs for i in range(pack.documents.size())]
            picked = {}
            adapter = PickerAdapter(items, picked)

            def toggle(view, position):
                pack, index = items[position]
                picked.setdefault(int(pack.set.id), set()).symmetric_difference_update((index,))
                adapter.mark(view, position)

            grid = jclass("android.widget.GridView")(activity)
            grid.setNumColumns(5)
            grid.setPadding(dp(16), 0, dp(16), 0)
            grid.setSelector(jclass("android.graphics.drawable.ColorDrawable")(0))
            grid.setOnItemClickListener(ItemClickListener(toggle))
            grid.setAdapter(adapter)

            def download(dialog, _):
                dialog.dismiss()
                chosen = [pack for pack in packs if picked.get(int(pack.set.id))]
                if chosen:
                    self.start_packs(chosen, [], self.live_alert(), picked)

            t = strings()
            dialog = AlertDialogBuilder(activity)
            dialog.set_title(t["pick"])
            dialog.set_view(grid, min(380, (len(items) + 4) // 5 * 54))
            dialog.set_positive_button(t["dl"], download)
            dialog.set_negative_button(LocaleController.getString(R.string.Cancel))
            dialog.show()
        except Exception as e:
            self.export_error(e)

    def show_link_dialog(self):
        from ui.alert import AlertDialogBuilder

        try:
            activity = get_last_fragment().getParentActivity()
            theme = jclass("org.telegram.ui.ActionBar.Theme")
            dp = AndroidUtilities.dp
            field = jclass("org.telegram.ui.Components.EditTextBoldCursor")(activity)
            field.setTextColor(theme.getColor(theme.key_dialogTextBlack))
            field.setHintTextColor(theme.getColor(theme.key_dialogTextHint))
            field.setHint("t.me/addstickers/…")
            field.setBackground(None)
            field.setPadding(dp(24), dp(8), dp(24), dp(8))
            field_ref = jclass("java.lang.ref.WeakReference")(field)

            def download(dialog, _):
                inputs = []
                for name in pack_names(str(field_ref.get().getText())):
                    input_set = TLRPC.TL_inputStickerSetShortName()
                    input_set.short_name = name
                    inputs.append(input_set)

                dialog.dismiss()
                self.start_packs([], inputs)

            t = strings()
            dialog = AlertDialogBuilder(activity)
            dialog.set_title(t["by_link"])
            dialog.set_view(field)
            dialog.set_positive_button(t["dl"], download)
            dialog.set_negative_button(LocaleController.getString(R.string.Cancel))
            dialog.show()
        except Exception as e:
            self.export_error(e)

    def download_installed(self, emoji):
        from ui.alert import AlertDialogBuilder

        try:
            media = MediaDataController.getInstance(UserConfig.selectedAccount)
            kind = MediaDataController.TYPE_EMOJIPACKS if emoji else MediaDataController.TYPE_IMAGE
            packs = list(java_items(media.getStickerSets(kind)))
            t = strings()
            if not packs:
                self.show_always(t["empty"])
                return

            files = sum(pack.documents.size() for pack in packs if pack.documents is not None)

            def download(dialog, _):
                dialog.dismiss()
                self.start_packs(packs, [])

            dialog = AlertDialogBuilder(get_last_fragment().getParentActivity())
            dialog.set_title(t["installed_emoji" if emoji else "installed_stickers"])
            dialog.set_message(t["confirm"] % (len(packs), files))
            dialog.set_positive_button(t["dl"], download)
            dialog.set_negative_button(LocaleController.getString(R.string.Cancel))
            dialog.show()
        except Exception as e:
            self.export_error(e)

    def begin_export(self, sets, inputs, alert=None, picked=None):
        progress = None

        try:
            self._account = int(UserConfig.selectedAccount)
            progress = self.progress_open(alert)
            threading.Thread(
                target=self.run_alert_packs, args=(sets, inputs, progress, picked), daemon=True
            ).start()
        except Exception as e:
            self._account = None
            self.progress_close(progress)
            self.busy = False
            self.log("export start failed: " + str(e))
            self.show_error(strings()["error"])

    def resolve_packs(self, sets, inputs):
        packs = []
        known = set()
        requested = set()
        missing = False

        def keys(info):
            result = set()
            pid = getattr(info, "id", 0)
            name = str(getattr(info, "short_name", "") or "").strip().lower()

            if pid:
                result.add(("id", int(pid)))
            if name:
                result.add(("name", name))

            return result

        def add(pack):
            info = keys(pack.set)
            if info and info.intersection(known):
                return

            known.update(info)
            packs.append(pack)

        for pack in sets:
            if pack.documents is not None and pack.documents.size() > 0:
                add(pack)

        for input_set in inputs:
            if self.cancelled:
                break

            info = keys(input_set)
            if info.intersection(known) or info.intersection(requested):
                continue

            requested.update(info)

            try:
                pack = self.fetch_set_blocking(input_set)
                if pack is None or pack.documents is None or not pack.documents.size():
                    missing = True
                else:
                    add(pack)
            except Exception as e:
                missing = True
                self.log("pack lookup: " + str(e))

        return packs, missing

    def run_alert_packs(self, sets, inputs, progress, picked=None):
        try:
            packs, missing = self.resolve_packs(sets, inputs)
            if not self.cancelled and (missing or not packs):
                self.show_error(strings()["error"])

            seen = set() if self.get_setting("skip_duplicates", False) else None
            for pack in packs:
                if self.cancelled:
                    break

                only = picked.get(int(pack.set.id)) if picked is not None else None
                self.run_pack(pack, progress, seen, only)
        except Exception as e:
            self.log("pack export error: " + str(e))
            self.show_error(strings()["error"])
        finally:
            self._account = None
            self.progress_close(progress)
            self.busy = False

    def fetch_set_blocking(self, input_set, timeout=20):
        box = {}
        done = threading.Event()

        def callback(pack):
            box["pack"] = pack
            done.set()

        self.fetch_set(input_set, callback)
        deadline = time.monotonic() + timeout
        while not done.wait(0.2):
            if self.cancelled or time.monotonic() >= deadline:
                return None

        return box.get("pack")

    def fetch_set(self, input_set, callback):
        account = self._account

        try:
            cached = MediaDataController.getInstance(account).getStickerSet(input_set, True)
            if cached is not None and cached.documents is not None and cached.documents.size() > 0:
                callback(cached)
                return
        except Exception as e:
            self.log("cache lookup failed: " + str(e))

        req = TLRPC.TL_messages_getStickerSet()
        req.stickerset = input_set
        req.hash = 0

        def on_response(response, error=None, *_):
            ok = response is not None and hasattr(response, "documents")
            callback(response if ok else None)

        ConnectionsManager.getInstance(account).sendRequest(req, ResponseDelegate(on_response))

    def base_folder(self):
        return safe_name(self.get_setting("folder", DEFAULT_FOLDER), DEFAULT_FOLDER)

    def export_error(self, reason):
        title = strings()["error"]
        message = str(reason)[:650]
        self.log(message)

        def run():
            try:
                from ui.alert import AlertDialogBuilder

                dialog = AlertDialogBuilder(get_last_fragment().getParentActivity())
                dialog.set_title(title)
                dialog.set_message(message)
                dialog.set_positive_button("OK")
                dialog.set_negative_button(
                    LocaleController.getString(R.string.Copy),
                    lambda *_: AndroidUtilities.addToClipboard(message),
                )
                dialog.show()
            except Exception:
                BulletinHelper.show_error(title + "\n" + message[:160])

        run_on_ui_thread(run, 250)

    def run_single(self, document, progress):
        try:
            ok = self.export_doc(document, document, 0, "", progress=progress)
            if self.cancelled:
                return

            if ok:
                self.single_update(progress, 2, 100)
                folder = self.base_folder()
                text = strings()["saved"] % folder
                self.notify_saved(text, folder)
            else:
                self.show_error(strings()["error"])
        except Exception as e:
            if not self.cancelled:
                self.export_error(e)
        finally:
            self._account = self._override = None
            self.progress_close(progress)
            self.busy = False

    def to_gallery(self):
        return int(self.get_setting("destination", 0)) == 1

    def pack_files(self, relative):
        files = {}
        self._found_root = "Download"
        if jclass("android.os.Build$VERSION").SDK_INT < 29:
            roots = [Environment.DIRECTORY_DOWNLOADS]
            if self.to_gallery():
                roots.append(Environment.DIRECTORY_DCIM)

            for name in roots:
                root = Environment.getExternalStoragePublicDirectory(name)
                for file in File(root, relative).listFiles() or []:
                    if file.isFile() and file.length() > 0:
                        self._found_root = str(name)
                        files[str(file.getName())] = str(file.getAbsolutePath())

            return files

        resolver = ApplicationLoader.applicationContext.getContentResolver()
        sources = [("Downloads", "Download/")]
        if self.to_gallery():
            sources.extend([("Images$Media", "DCIM/"), ("Video$Media", "DCIM/")])

        for table, root in sources:
            cursor = resolver.query(
                jclass("android.provider.MediaStore$" + table).EXTERNAL_CONTENT_URI,
                ["_display_name", "_id"],
                "relative_path=? AND _size>0 AND is_pending=0",
                [root + relative + "/"],
                None,
            )

            if cursor is not None:
                try:
                    while cursor.moveToNext():
                        self._found_root = root.rstrip("/")
                        files[str(cursor.getString(0))] = str(cursor.getLong(1))
                finally:
                    cursor.close()

        return files

    def zip_entries(self, ref):
        import os
        from contextlib import ExitStack

        with ExitStack() as stack:
            if ref.isdigit():
                downloads = jclass("android.provider.MediaStore$Downloads").EXTERNAL_CONTENT_URI
                uri = jclass("android.content.ContentUris").withAppendedId(downloads, int(ref))
                resolver = ApplicationLoader.applicationContext.getContentResolver()
                fd = resolver.openFileDescriptor(uri, "r")
                stack.callback(fd.close)

                stream = stack.enter_context(os.fdopen(os.dup(fd.getFd()), "rb"))
            else:
                stream = ref

            archive = stack.enter_context(zipfile.ZipFile(stream))
            return sorted(i.filename for i in archive.infolist() if i.file_size > 0)

    def check_pack(self, pack, location, use_zip):
        docs = pack.documents
        relative = self.base_folder() if use_zip else location
        files = self.pack_files(relative)
        prefs = ApplicationLoader.applicationContext.getSharedPreferences(
            "emoji_exporter_packs_v1", 0
        )

        naming = int(self.get_setting("name_fmt", NAME_NUM_ID))
        key = json.dumps([str(pack.set.id), location, use_zip, naming])
        previous = json.loads(str(prefs.getString(key, "{}")))
        existing = set(files.values())
        indexed = naming in (NAME_ID, NAME_NUM_ID)
        profiles = {emoji: self.output_formats(emoji) for emoji in (False, True)}

        by_id = {}
        if not use_zip and naming == NAME_NUM_ID:
            for filename in files:
                match = re.fullmatch(r"\d+_(-?\d+)\.([a-z0-9]+)", filename)
                if match:
                    by_id.setdefault(match.groups(), []).append(filename)

        options = self.convert_options()
        signatures = []
        expected = []
        matched = set()
        needs_manifest = False

        for i in range(docs.size()):
            doc = docs.get(i)
            kind = kind_of(doc)
            emoji = custom_emoji(doc)
            formats = profiles[emoji]
            name = self.build_name(doc, i + 1)
            identity = str(doc.id) if not use_zip and naming == NAME_NUM_ID else name
            ext, fallback, verify = kind, "", False

            if kind in ("webp", "png"):
                target = self.static_format(kind, formats, options)
                verify = target is not None
                ext = target or kind
            elif kind == "tgs":
                ext, fallback = formats["tgs"], formats["still"]
                verify = (ext, fallback) != ("tgs", "tgs")
            elif kind == "webm":
                ext = formats["webm"]
                verify = ext != "webm"
                fallback = (formats["image"] or "webp") if verify and emoji else ""

            needs_manifest = needs_manifest or verify
            signature = [str(doc.id), identity, kind, ext, fallback]
            if verify:
                signature.extend(options.values())

            signature = json.dumps(signature)
            ext = "png" if ext == "frame" else ext
            signatures.append(signature)
            expected.append(name + "." + ext)

            if not use_zip:
                ref = previous.get(signature)
                if ref in existing or (not verify and indexed and expected[-1] in files):
                    matched.add(i)
                    if naming == NAME_NUM_ID and expected[-1] in by_id.get((str(doc.id), ext), []):
                        by_id[(str(doc.id), ext)].remove(expected[-1])
                elif not verify and by_id.get((str(doc.id), ext)):
                    by_id[(str(doc.id), ext)].pop()
                    matched.add(i)

        if use_zip:
            archive = location.rsplit("/", 1)[-1]
            refs = []
            if previous.get("docs") == signatures and previous.get("ref") in existing:
                refs.append(previous["ref"])

            if indexed and archive in files and files[archive] not in refs:
                refs.append(files[archive])

            for ref in refs:
                try:
                    names = self.zip_entries(ref)
                    if (
                        ref == previous.get("ref")
                        and previous.get("docs") == signatures
                        and names == previous.get("entries")
                    ) or (
                        not needs_manifest
                        and indexed
                        and [n for n in names if n != "pack.json"] == sorted(expected)
                    ):
                        matched.update(range(len(signatures)))
                        break
                except Exception as e:
                    self.log("ZIP check: " + str(e))

        return matched, (prefs, key, previous, signatures)

    def store_pack_check(self, state):
        if state is not None:
            prefs, key, records, _ = state

            try:
                prefs.edit().putString(key, json.dumps(records)).apply()
            except Exception as e:
                self.log("pack index: " + str(e))

    def save_manifest(self, pack, location, subdir, zf=None):
        if not self.get_setting("manifest", False):
            return

        data = self.pack_manifest(pack)
        if zf is not None:
            zf.writestr("pack.json", data)
        elif "pack.json" not in self.pack_files(location):
            self.save(subdir, "pack.json", "application/json", data)

    def pack_manifest(self, pack):
        emoji, keywords = {}, {}
        for item in java_items(pack.packs) if pack.packs is not None else ():
            for doc_id in java_items(item.documents):
                emoji.setdefault(int(doc_id), []).append(str(item.emoticon))

        for item in java_items(pack.keywords) if pack.keywords is not None else ():
            keywords[int(item.document_id)] = [str(word) for word in java_items(item.keyword)]

        items = []
        for index, doc in enumerate(java_items(pack.documents), 1):
            doc_id = int(doc.id)
            items.append(
                {
                    "number": index,
                    "id": str(doc_id),
                    "emoji": emoji.get(doc_id) or [emoji_of(doc)],
                    "keywords": keywords.get(doc_id, []),
                }
            )

        name = str(pack.set.short_name or "")
        section = "addemoji" if pack.set.emojis else "addstickers"
        info = {
            "title": str(pack.set.title or ""),
            "name": name,
            "link": f"https://t.me/{section}/{name}",
            "items": items,
        }
        return json.dumps(info, ensure_ascii=False, indent=2).encode("utf-8")

    def run_pack(self, pack, progress, seen=None, only=None):
        t = strings()
        zf = None
        tmp_path = None
        state = None
        dirty = False

        try:
            docs = pack.documents
            indexes = [i for i in range(docs.size()) if only is None or i in only]
            total = len(indexes)
            short_name = str(pack.set.short_name or pack.set.title or "pack")
            pack_name = safe_name(short_name, "pack") + ("" if only is None else "_selected")
            use_zip = bool(self.get_setting("zip", False))
            subdir = ""

            if self.get_setting("per_pack", True) and not use_zip:
                subdir = pack_folder_name(
                    pack.set, int(self.get_setting("pack_folder_fmt", DEFAULT_PACK_FOLDER_FMT))
                )

            if use_zip:
                location = self.base_folder() + "/" + pack_name + ".zip"
                open_path = self.base_folder()
            else:
                location = self.base_folder() + ("/" + subdir if subdir else "")
                open_path = location

            skip = set()

            try:
                skip, state = self.check_pack(pack, location, use_zip)
                skip.intersection_update(indexes)
            except Exception as e:
                self.log("pack check: " + str(e))

            if self.cancelled:
                return

            if total and len(skip) == total:
                label = t["pack_exists"]
                root = self._found_root
                if not use_zip:
                    self.save_manifest(pack, location, subdir)

                self._saved_root = root
                self.notify_saved(label + " | Downloads/" + location, open_path, location)
                return

            if progress is not None:
                self.progress_update(progress, 0, total - len(skip))
            if use_zip:
                cache_dir = ApplicationLoader.applicationContext.getCacheDir()
                tmp_path = str(
                    File(cache_dir, "emoji_exporter_%d.zip" % int(time.time())).getAbsolutePath()
                )
                zf = zipfile.ZipFile(tmp_path, "w", zipfile.ZIP_DEFLATED)

            loader = get_file_loader(self._account)
            queued = set()
            if progress is None:
                count = total - len(skip)
                if seen is not None:
                    pending = {int(docs.get(i).id) for i in indexes if i not in skip}
                    count = len(pending - seen)

                self.notify_start(progress, count, str(pack.set.title or short_name))

            for i in indexes:
                if self.cancelled:
                    return

                if i in skip:
                    continue

                doc = docs.get(i)
                if seen is not None and (int(doc.id) in seen or int(doc.id) in queued):
                    continue

                queued.add(int(doc.id))
                path = loader.getPathToAttach(doc, True)
                if not (path and path.exists() and path.length() > 0):
                    loader.loadFile(doc, pack, 1, 1)

            self.save_manifest(pack, location, subdir, zf)

            remaining = total - len(skip)
            done = 0
            pack_seen = set(seen) if use_zip and seen is not None else seen
            ok = 0
            first_error = None

            for i in indexes:
                if self.cancelled:
                    break

                if i in skip:
                    continue

                self._pack_output = None

                try:
                    if progress is not None:
                        progress["item"] = (done + 1, remaining)

                    result = self.export_doc(
                        docs.get(i), pack, i + 1, subdir, zf, progress=progress, seen=pack_seen
                    )

                    if result == "skipped":
                        skip.add(i)
                    elif result:
                        ok += 1
                        if state and not use_zip and self._pack_output:
                            state[2][state[3][i]] = self._pack_output
                            dirty = True
                except Exception as e:
                    if first_error is None:
                        first_error = str(e)

                    self.log("item %d failed: %s" % (i + 1, e))

                done += 1
                if progress is not None:
                    self.progress_update(progress, done, remaining)
                elif done % PROGRESS_EVERY == 0 and done < remaining:
                    self.show(t["progress"] % (done, remaining))

            if zf is not None:
                if self.cancelled:
                    return

                entries = sorted(zf.namelist())
                zf.close()
                zf = None

                if self.cancelled:
                    return

                if ok + len(skip) != total:
                    self.export_error(first_error or t["error"])
                    return

                if ok > 0:
                    self._pack_output = None
                    self.save_file("", pack_name + ".zip", "application/zip", tmp_path)
                    if state and only is None and ok == total and self._pack_output:
                        state[2].update(ref=self._pack_output, docs=state[3], entries=entries)
                        dirty = True

                    if seen is not None:
                        seen.update(pack_seen)

            self.log("pack done: %d/%d -> %s" % (ok, total, location))
            if self.cancelled:
                return

            if len(skip) == total and total:
                self.show("%s %d" % (t["skipped"], total))
                return

            if not ok:
                if first_error:
                    self.export_error(first_error)
                else:
                    self.show_error(t["error"])
            else:
                summary = t["saved_pack"] % (ok, total, location)
                if skip:
                    summary += " | %s %d" % (t["skipped"], len(skip))

                self.notify_saved(summary, open_path, location)
        except Exception as e:
            if not self.cancelled:
                self.export_error(e)
        finally:
            if dirty:
                self.store_pack_check(state)
            if zf is not None:
                try:
                    zf.close()
                except Exception:
                    pass

            if tmp_path:
                try:
                    File(tmp_path).delete()
                except Exception:
                    pass

    def ensure_file(self, doc, parent, progress=None, limit=95):
        loader = get_file_loader(self._account)

        path = loader.getPathToAttach(doc, True)
        if path and path.exists() and path.length() > 0:
            return path

        loader.loadFile(doc, parent, 1, 1)
        try:
            key = loader.getAttachFileName(doc)
            tracker = jclass("org.telegram.messenger.ImageLoader").getInstance()
        except Exception:
            tracker = None

        received = 0.0
        deadline = time.monotonic() + FILE_TIMEOUT
        while time.monotonic() < deadline:
            if self.cancelled:
                return None

            time.sleep(0.25)
            if tracker is not None:
                try:
                    fraction = tracker.getFileProgress(key)
                    if fraction is not None:
                        fraction = min(1.0, float(str(fraction)))
                        if fraction > received:
                            received = fraction
                            deadline = time.monotonic() + FILE_TIMEOUT

                        self.single_update(progress, 0, limit * fraction)
                except Exception:
                    tracker = None

            path = loader.getPathToAttach(doc, True)
            if path and path.exists() and path.length() > 0:
                return path

        return None

    def build_name(self, doc, index):
        fmt = int(self.get_setting("name_fmt", NAME_NUM_ID))
        doc_id = str(doc.id)
        number = "%03d" % index if index else ""

        if fmt == NAME_ID:
            parts = [doc_id]
        elif fmt == NAME_NUM:
            parts = [number]
        elif fmt == NAME_NUM_EMOJI:
            parts = [number, safe_name(emoji_of(doc), "")]
        else:
            parts = [number, doc_id]

        name = "_".join(p for p in parts if p)
        return name or doc_id

    def format_index(self, emoji, key):
        prefix = "emoji_" if emoji else "sticker_"
        return int(self.get_setting(prefix + key, int(self.get_setting(key, 0))))

    def output_formats(self, emoji):
        formats = {
            "image": (None, "png", "svg", "jpg", "webp")[self.format_index(emoji, "static_fmt")],
            "still": STILL_TGS[self.format_index(emoji, "still_tgs_fmt")],
            "tgs": list(format_names("tgs"))[self.format_index(emoji, "anim_fmt")],
            "webm": list(format_names("webm"))[self.format_index(emoji, "video_fmt")],
            "gif": list(format_names("gif"))[int(self.get_setting("gif_fmt", 0))],
        }
        formats.update(self._override or {})
        return formats

    def convert_options(self):
        return {
            "size": SIZES[int(self.get_setting("size", 0))],
            "fps": FRAME_RATES[int(self.get_setting("fps", 0))],
            "background": BACKGROUNDS[int(self.get_setting("background", 0))],
            "frame": int(self.get_setting("frame_pos", 0)),
        }

    def static_format(self, kind, formats, options):
        target = formats["image"]
        return None if target == kind and not options["size"] else target

    def convert_file(
        self,
        source,
        kind,
        target,
        name,
        subdir,
        zf,
        index,
        options,
        progress=None,
        still_format=None,
    ):
        suffix = "." + target
        tmp = File.createTempFile(
            "emoji_export_", suffix, ApplicationLoader.applicationContext.getCacheDir()
        )
        path = str(tmp.getAbsolutePath())

        try:
            try:
                last = -1
                last_time = 0
                label = strings()["stages"][1]

                def report(done, total):
                    nonlocal last, last_time
                    percent = min(100, int(100 * done / max(1, total)))
                    now = time.monotonic()

                    if percent == last or (percent not in (0, 100) and now - last_time < 0.1):
                        return

                    last, last_time = percent, now
                    item = progress.get("item")
                    shown = "PNG" if target == "frame" else target.upper()
                    text = f"{label} | {shown} | {percent}%"

                    if item:
                        text += " | %d/%d" % item

                    def update():
                        dialog = progress.get("dialog")
                        if dialog is not None and not self.cancelled:
                            try:
                                dialog.setMessage(text)
                                dialog.setProgress(percent)
                            except Exception as e:
                                self.log("conversion progress: " + str(e))

                    run_on_ui_thread(update)

                if progress is not None and "open" not in progress:
                    report(0, 1)

                def on_conversion(output):
                    nonlocal target
                    target = output
                    if index == 0 and kind == "tgs":
                        self.start_conversion(progress)
                        if progress is not None:
                            report(0, 1)

                actual = convert_animation(
                    source,
                    kind,
                    target,
                    path,
                    lambda: self.cancelled,
                    options,
                    report if progress is not None else None,
                    still_format,
                    on_conversion,
                )

                if progress is not None:
                    report(1, 1)
                if actual:
                    target = actual
                    suffix = "." + actual
            except InterruptedError:
                return False
            except Exception as e:
                raise RuntimeError(
                    "%s → %s\n%s: %s" % (kind.upper(), target.upper(), type(e).__name__, e)
                ) from e

            if self.cancelled:
                return False

            self.single_update(progress, 2, 100)
            with open(path, "rb") as f:
                header = f.read(12)

            if not (
                {
                    "svg": header.startswith(b"<svg "),
                    "json": bool(header),
                    "tgs": header.startswith(b"\x1f\x8b"),
                    "jpg": header.startswith(b"\xff\xd8\xff"),
                    "png": header.startswith(b"\x89PNG\r\n\x1a\n"),
                    "webp": header[:4] == b"RIFF" and header[8:12] == b"WEBP",
                    "gif": header.startswith(b"GIF89a"),
                    "mp4": header[4:8] == b"ftyp",
                    "webm": header.startswith(bytes.fromhex("1a45dfa3")),
                }[target]
            ):
                raise ValueError("Invalid output file")

            if zf is None:
                mime = ("image/" if target in ("gif", "webp", "png") else "video/") + target
                mime = {
                    "svg": "image/svg+xml",
                    "jpg": "image/jpeg",
                    "json": "application/json",
                    "tgs": "application/octet-stream",
                }.get(target, mime)
                self.save_file(subdir, name + suffix, mime, path)
            else:
                zf.write(path, name + suffix)

            return True
        finally:
            tmp.delete()

    def export_doc(
        self, doc, parent, index, subdir, zf=None, progress=None, seen=None, as_emoji=False
    ):
        if seen is not None and int(doc.id) in seen:
            return "skipped"

        result = self.write_document(doc, parent, index, subdir, zf, progress, as_emoji)
        if result and seen is not None:
            seen.add(int(doc.id))

        return result

    def write_document(self, doc, parent, index, subdir, zf=None, progress=None, as_emoji=False):
        kind = kind_of(doc)
        mime = str(doc.mime_type or "application/octet-stream")
        emoji = as_emoji or custom_emoji(doc)
        formats = self.output_formats(emoji)
        options = self.convert_options()

        def conversion(kind):
            target = None
            if kind == "tgs":
                target = formats["tgs"]
                if target == formats["still"] == "tgs":
                    return None
            elif kind == "webm":
                target = formats["webm"] if formats["webm"] != "webm" else None
            elif kind == "gif" or mime == "video/mp4":
                target = formats["gif"]
                if target == ("gif" if kind == "gif" else "mp4"):
                    target = None

            return target

        target = conversion(kind)
        announced = index == 0 and kind in ("gif", "video") and bool(target)
        if announced:
            self.start_conversion(progress)

        path = self.ensure_file(
            doc,
            parent,
            None if progress and progress.get("item") else progress,
            15 if target else 95,
        )

        if path is None or getattr(self, "cancelled", False):
            return False

        name = self.build_name(doc, index)
        abs_path = str(path.getAbsolutePath())
        if kind in ("tgs", "webm", "png", "webp"):
            actual, animated = image_container(abs_path)
            if actual in ("png", "webp"):
                if animated:
                    with open(abs_path, "rb") as source:
                        self.put(
                            zf, subdir, name + "." + actual, "image/" + actual, data=source.read()
                        )

                    return True

                kind, mime, target = actual, "image/" + actual, None
            elif actual in ("tgs", "webm"):
                kind = actual
                mime = TGS_MIME if kind == "tgs" else "video/webm"
                target = conversion(kind)

        static = self.static_format(kind, formats, options) if kind in ("webp", "png") else None
        if index == 0 and not announced:
            if static or (kind == "webm" and target):
                self.start_conversion(progress)

        if target:
            still = formats["still"] if kind == "tgs" else None
            if kind == "webm":
                still = formats["image"] or "webp"

            return self.convert_file(
                abs_path, kind, target, name, subdir, zf, index, options, progress, still
            )

        if progress is not None:
            if static:
                self.single_update(progress, 1, 50)
            else:
                self.single_update(progress, 2, 95)

        if kind == "tgs":
            with open(abs_path, "rb") as f:
                data = tgs_bytes(f.read())

            self.put(zf, subdir, name + ".tgs", "application/octet-stream", data=data)
            return True

        if static:
            bitmap = BitmapFactory.decodeFile(abs_path)
            if bitmap is None:
                raise IOError("Image decode failed")

            try:
                data = image_bytes(bitmap, static, options)
            finally:
                bitmap.recycle()

            mime = {"svg": "image/svg+xml", "jpg": "image/jpeg"}.get(static, "image/" + static)
            self.put(zf, subdir, name + "." + static, mime, data)
            return True

        ext = (
            {
                "webp": ".webp",
                "png": ".png",
                "gif": ".gif",
                "webm": ".webm",
                "video": ".mp4",
            }.get(kind)
            or mimetypes.guess_extension(mime)
            or ".bin"
        )

        with open(abs_path, "rb") as f:
            data = f.read()

        self.put(zf, subdir, name + ext, mime, data=data)
        return True

    def write_output(self, subdir, name, mime, writer):
        relative = self.base_folder() + ("/" + subdir if subdir else "")
        resolver = uri = file = None
        self._pack_output = None
        gallery = self.to_gallery() and mime in GALLERY_TYPES
        root_name = "DCIM" if gallery else "Download"

        try:
            if self.cancelled:
                raise InterruptedError()

            if jclass("android.os.Build$VERSION").SDK_INT >= 29:
                resolver = ApplicationLoader.applicationContext.getContentResolver()
                table = "Downloads"
                if gallery:
                    table = "Video$Media" if mime.startswith("video/") else "Images$Media"

                collection = jclass("android.provider.MediaStore$" + table).EXTERNAL_CONTENT_URI
                values = ContentValues()
                values.put("_display_name", name)
                values.put("mime_type", mime)
                values.put("relative_path", root_name + "/" + relative)
                values.put("is_pending", jclass("java.lang.Integer")(1))

                uri = resolver.insert(collection, values)
                if uri is None:
                    raise IOError("MediaStore insert failed")

                out = resolver.openOutputStream(uri)
            else:
                root = Environment.getExternalStoragePublicDirectory(
                    Environment.DIRECTORY_DCIM if gallery else Environment.DIRECTORY_DOWNLOADS
                )
                folder = File(root, relative)
                folder.mkdirs()
                stem, dot, ext = name.rpartition(".")

                for i in range(10000):
                    candidate = File(folder, name if not i else "%s (%d).%s" % (stem, i, ext))
                    if candidate.createNewFile():
                        file = candidate
                        break

                if file is None:
                    raise IOError("No free filename")

                out = FileOutputStream(file)

            if out is None:
                raise IOError("Cannot open output stream")

            try:
                writer(out)
                out.flush()
            finally:
                out.close()

            if self.cancelled:
                raise InterruptedError()

            if uri is not None:
                ready = ContentValues()
                ready.put("is_pending", jclass("java.lang.Integer")(0))
                if resolver.update(uri, ready, None, None) != 1:
                    raise IOError("MediaStore commit failed")

                self._pack_output = str(uri.getLastPathSegment())
            else:
                self._pack_output = str(file.getAbsolutePath())
                if gallery:
                    jclass("android.media.MediaScannerConnection").scanFile(
                        ApplicationLoader.applicationContext, [self._pack_output], None, None
                    )

            self._saved_root = root_name
        except Exception:
            try:
                if uri is not None:
                    resolver.delete(uri, None, None)
                elif file is not None:
                    file.delete()
            except Exception as e:
                self.log("output cleanup: " + str(e))

            raise

    def put(self, zf, subdir, name, mime, data):
        if zf is None:
            self.save(subdir, name, mime, data)
        else:
            zf.writestr(name, data)

    def save_file(self, subdir, name, mime, path):
        def write(out):
            with open(path, "rb") as f:
                while True:
                    if self.cancelled:
                        raise InterruptedError()

                    chunk = f.read(262144)
                    if not chunk:
                        break

                    out.write(chunk)

        self.write_output(subdir, name, mime, write)

    def save(self, subdir, name, mime, data):
        if not data:
            raise IOError("Empty file")

        self.write_output(subdir, name, mime, lambda out: out.write(data))

    def menu_settings(self):
        m = strings()

        def update_chat(*_):
            if not self._direct_chat:
                run_on_ui_thread(self.sync_chat_actions, 100)

        rows = [
            Selector(
                key="menu_position",
                text=m["placement"],
                default=0,
                items=[m["priority"], m["bottom"]],
            )
        ]

        for group, header in (("chat", m["chat_messages"]), ("preview", m["preview"])):
            rows.extend([Divider(text=""), Header(text=header)])
            for kind, label in (("sticker", m["stickers"]), ("emoji", m["emoji"]), ("gif", "GIF")):
                rows.append(
                    Switch(
                        key="menu_" + group + "_" + kind,
                        text=label,
                        default=True,
                        on_change=update_chat if group == "chat" else None,
                    )
                )

        rows.extend(
            [
                Divider(text=""),
                Header(text=m["pack_menus"]),
                Switch(key="menu_pack_sticker", text=m["sticker_packs"], default=True),
                Switch(key="menu_pack_emoji", text=m["emoji_packs"], default=True),
                Divider(text=""),
                Header(text=m["extra"]),
                Switch(key="menu_as", text=m["dl_as"], default=True),
                Switch(key="menu_pick", text=m["pick"], default=True),
                Switch(key="copy_id", text=m["copy_id_item"], default=True),
                Switch(key="hide_native", text=m["hide_native"], default=True),
            ]
        )

        return rows

    def media_settings(self, emoji):
        t = strings()
        static, animated = t["formats"]
        image, vector, video = t["types"]
        prefix = "emoji_" if emoji else "sticker_"

        def row(key, label, options):
            return Selector(
                key=prefix + key,
                text=label,
                default=self.format_index(emoji, key),
                items=mark_original(options),
            )

        return [
            Header(text=static),
            row("static_fmt", image, ["WebP/PNG", "PNG", "SVG", "JPG", "WebP"]),
            row("still_tgs_fmt", vector, ["TGS", "WebP", "PNG", "SVG", "JPG"]),
            Divider(text=""),
            Header(text=animated),
            row("anim_fmt", vector, list(format_names("tgs").values())),
            row("video_fmt", video, list(format_names("webm").values())),
        ]

    def conversion_settings(self):
        t = strings()
        return [
            Selector(
                key="size",
                text=t["size"],
                default=0,
                items=[t["original"].capitalize(), *(f"{size} px" for size in SIZES[1:])],
            ),
            Selector(
                key="fps",
                text=t["fps"],
                default=0,
                items=[t["auto"], *(f"{rate} FPS" for rate in FRAME_RATES[1:])],
            ),
            Selector(key="background", text=t["background"], default=0, items=list(t["colors"])),
            Selector(key="frame_pos", text=t["frame_pos"], default=0, items=list(t["frames"])),
            Divider(text=t["conversion_note"]),
        ]

    def open_author_link(self, url):
        try:
            activity = get_last_fragment().getParentActivity()
            jclass("org.telegram.messenger.browser.Browser").openUrl(activity, url)
        except Exception as error:
            self.log("Author link: " + str(error))
            self.show_error(strings()["error"])

    def create_settings(self):
        t = strings()
        repository = t["repository"]
        author = t["author"]
        chat_id = t["chat_id"]
        folder_label, title, username = t["pack_folder"]

        return [
            Header(text=t["sections"][0]),
            Text(text=t["stickers"], create_sub_fragment=lambda: self.media_settings(False)),
            Text(text=t["emoji"], create_sub_fragment=lambda: self.media_settings(True)),
            Selector(
                key="gif_fmt",
                text=t["media"][1],
                default=0,
                items=mark_original(list(format_names("gif").values())),
            ),
            Text(text=t["conversion"], create_sub_fragment=self.conversion_settings),
            Divider(text=""),
            Header(text=t["sections"][1]),
            Selector(
                key="name_fmt",
                text=t["name_fmt"],
                default=NAME_NUM_ID,
                items=[t["name_id"], t["name_num_id"], t["name_num"], t["name_num_emoji"]],
            ),
            Selector(
                key="destination",
                text=t["destination"],
                default=0,
                items=["Downloads", t["gallery"]],
            ),
            Input(key="folder", text=t["folder"], default=DEFAULT_FOLDER, subtext=""),
            Switch(key="per_pack", text=t["per_pack"], default=True),
            Selector(
                key="pack_folder_fmt",
                text=folder_label,
                default=DEFAULT_PACK_FOLDER_FMT,
                items=[title, username, f"{title} ({username})"],
            ),
            Selector(
                key="chat_folder_fmt",
                text=t["chat_folder"],
                default=0,
                items=[
                    f"{t['chat_name']} ({t['message_id']})",
                    t["chat_name"],
                    f"{t['date']} ({t['message_id']})",
                    chat_id + " + " + t["message_id"],
                ],
            ),
            Switch(key="zip", text=t["zip"], default=False),
            Switch(key="manifest", text=t["manifest"], default=False),
            Switch(key="skip_duplicates", text=t["skip_duplicates"], default=False),
            Divider(text=""),
            Header(text=t["collections"]),
            Text(
                text=t["favorites"],
                icon="msg_download",
                on_click=lambda *_: self.start_collection("favorites", "Favorite Stickers"),
            ),
            Text(
                text=t["saved_gifs"],
                icon="msg_download",
                on_click=lambda *_: self.start_collection("saved_gifs", "Saved GIFs"),
            ),
            Text(
                text=t["recent"],
                icon="msg_download",
                on_click=lambda *_: self.start_collection("recent", "Recent Stickers"),
            ),
            Text(
                text=t["installed_stickers"],
                icon="msg_download",
                on_click=lambda *_: self.download_installed(False),
            ),
            Text(
                text=t["installed_emoji"],
                icon="msg_download",
                on_click=lambda *_: self.download_installed(True),
            ),
            Text(
                text=t["by_link"],
                icon="msg_link",
                on_click=lambda *_: self.show_link_dialog(),
            ),
            Divider(text=""),
            Header(text=t["sections"][2]),
            Text(text=t["context_menus"], create_sub_fragment=self.menu_settings),
            Switch(key="progress_dlg", text=t["progress_dlg"], default=True),
            Switch(key="notify", text=t["notify"], default=True),
            Divider(text=""),
            Header(text=author),
            Text(
                text="Telegram",
                icon="msg_channel",
                on_click=lambda *_: self.open_author_link("https://t.me/mochensky"),
            ),
            Text(
                text="GitHub",
                icon="msg_link",
                on_click=lambda *_: self.open_author_link("https://github.com/mochensky"),
            ),
            Text(
                text=repository,
                icon="msg_link",
                on_click=lambda *_: self.open_author_link(
                    "https://github.com/mochensky/sticker-emoji-gif-exporter"
                ),
            ),
        ]
