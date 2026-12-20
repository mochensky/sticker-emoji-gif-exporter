import base64
import json
import struct
import gzip
import mimetypes
import re
import threading
import time
import zipfile

from android.content import ContentValues, Intent
from android.graphics import BitmapFactory
from android.os import Environment
from android_utils import run_on_ui_thread, OnClickListener
from base_plugin import BasePlugin, MethodHook
from client_utils import get_file_loader, get_last_fragment
from hook_utils import find_class, get_private_field
from java import dynamic_proxy, jclass
from java.io import File, FileOutputStream
from java.lang import Runnable
from org.telegram.messenger import (
    AndroidUtilities,
    ApplicationLoader,
    LocaleController,
    MediaDataController,
    MessageObject,
    R,
    UserConfig,
)
from org.telegram.tgnet import ConnectionsManager, RequestDelegate, TLRPC
from org.telegram.ui.ActionBar import ActionBarMenuItem
from ui.bulletin import BulletinHelper
from ui.settings import Text, Header, Switch, Selector, Input, Divider

__id__ = "sticker_emoji_gif_exporter"
__name__ = "Sticker, Emoji & GIF Exporter"
__description__ = "Самый многофункциональный плагин для скачивания стикеров, эмодзи и гифок."
__author__ = "@mochensky"
__version__ = "1.0.0"
__icon__ = "sticker_emoji_gif_exporter/0"
__min_version__ = "13.1.1"

DEFAULT_FOLDER = "Sticker, Emoji & GIF Exporter"
TGS_MIME = "application/x-tgsticker"
FILE_TIMEOUT = 40
ALERT_MENU_ID = 918274
PROGRESS_EVERY = 10

NAME_ID, NAME_NUM_ID, NAME_NUM, NAME_NUM_EMOJI = 0, 1, 2, 3

DEFAULT_PACK_FOLDER_FMT = 2
