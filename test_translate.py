#!/usr/bin/env python3
"""離線翻譯 smoke tests；只呼叫本機 translate_text，不送出 LINE 訊息。"""
import importlib.util
import os
import re
from pathlib import Path

# 強制使用合成憑證，並阻止載入 .env。
os.environ["LINE_CHANNEL_SECRET"] = "offline-smoke-test-secret"
os.environ["LINE_CHANNEL_ACCESS_TOKEN"] = "offline-smoke-test-token"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
import dotenv
dotenv.load_dotenv = lambda *args, **kwargs: None

module_path = Path(__file__).with_name("line-translator.py")
spec = importlib.util.spec_from_file_location("line_translator_smoke", module_path)
if spec is None or spec.loader is None:
    raise RuntimeError(f"Cannot load translator module: {module_path}")
translator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(translator)

cases = [
    ("繁中→印尼文", "今天的天氣很好，謝謝你。", "id", (("hari", "baik", "bagus"), ("terima kasih",))),
    ("繁中→印尼文", "你吃飯了嗎？", "id", (("makan",),)),
    ("印尼文→繁中", "Selamat pagi, apa kabar?", "zh", (("早上好", "早安"), ("你好嗎", "好嗎"))),
    ("印尼文→繁中", "Terima kasih banyak, sampai jumpa besok.", "zh", (("謝謝", "感謝"), ("明天見", "明天再見"))),
    ("英文→繁中", "Good morning, how are you?", "zh", (("早上好", "早安"), ("你好嗎", "好嗎"))),
]

failures = []
for label, text, target, marker_groups in cases:
    result = translator.translate_text(text)
    output = result.partition("\n")[2].strip()
    has_han = bool(re.search(r"[\u4e00-\u9fff]", output))
    if target == "id":
        valid_language = not has_han
    else:
        valid_language = has_han and not any(char in output for char in "吗见谢")
    valid_content = all(any(marker in output for marker in group) for group in marker_groups)
    passed = valid_language and valid_content and bool(output)
    print(f"{'PASS' if passed else 'FAIL'} {label}: {output}")
    if not passed:
        failures.append(label)

print(f"smoke_tests={len(cases)} passed={len(cases) - len(failures)} failed={len(failures)}")
if failures:
    raise SystemExit(1)
