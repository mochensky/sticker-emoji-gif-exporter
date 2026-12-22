import ast
from pathlib import Path

root = Path(__file__).resolve().parent
parts = (
    "metadata",
    "translations",
    "helpers",
    "encoding",
    "svg",
    "animation",
    "documents",
    "menus",
    "main",
)
source = (
    "\n\n\n".join((root / (name + ".py")).read_text(encoding="utf-8").strip() for name in parts)
    + "\n"
)
output = root / "sticker_emoji_gif_exporter.plugin"
compile(source, str(output), "exec")
catalog = ast.literal_eval(
    ast.parse((root / "translations.py").read_text(encoding="utf-8")).body[0].value
)
for language, labels in catalog.items():
    if labels.keys() != catalog["en"].keys():
        raise ValueError(f"Check translation keys for {language}")
output.write_text(source, encoding="utf-8", newline="\n")
print(output)
