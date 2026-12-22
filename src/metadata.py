import base64
import io
import json
import struct
import gzip
import mimetypes
import re
import threading
import time
import zipfile
import zlib

from android.content import ContentValues, Intent
from android.graphics import BitmapFactory
from android.os import Environment
from android_utils import run_on_ui_thread, OnClickListener
from base_plugin import BasePlugin, MethodHook
from client_utils import get_file_loader, get_last_fragment
from hook_utils import find_class, get_private_field
from PIL import Image, ImageChops
from java import cast, dynamic_proxy, jclass, jint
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
__description__ = "Скачивает стикеры, эмодзи и гифки: по одному, целыми паками или в ZIP. Конвертирует в PNG, JPG, SVG, WebP, APNG, GIF, MP4 и WebM."
__author__ = "@mochensky"
__version__ = "1.0.0"
__icon__ = "sticker_emoji_gif_exporter/0"
__min_version__ = "13.1.1"

DEFAULT_FOLDER = "Sticker, Emoji & GIF Exporter"
TGS_MIME = "application/x-tgsticker"
FILE_TIMEOUT = 40
ALERT_MENU_ID = 918274
ALERT_PICK_ID = 918273
GALLERY_TYPES = ("image/webp", "image/png", "image/jpeg", "image/gif", "video/mp4", "video/webm")
PARENTS = {"favorites": "fav", "saved_gifs": "gif", "recent": "recent"}
PROGRESS_EVERY = 10

SIZES = (0, 1024, 512, 320, 256, 128, 100)
FRAME_RATES = (0, 10, 15, 20, 25, 30, 50, 60)
BACKGROUNDS = (-16777216, -1, -16711936)

NAME_ID, NAME_NUM_ID, NAME_NUM, NAME_NUM_EMOJI = 0, 1, 2, 3

DEFAULT_PACK_FOLDER_FMT = 2
