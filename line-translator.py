import os
import time
import re  # 用來偵測中文字
import json  # 解析 webhook body，擋空 events
from flask import Flask, request, abort
from dotenv import load_dotenv
from opencc import OpenCC
import argostranslate.translate as argos_translate
from langdetect import DetectorFactory, LangDetectException, detect

# LINE Bot SDK v3 相關模組
from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import Configuration, ApiClient, MessagingApi, ReplyMessageRequest, TextMessage
from linebot.v3.webhooks import MessageEvent, TextMessageContent

# 載入 .env
load_dotenv()
channel_secret = os.getenv('LINE_CHANNEL_SECRET')
channel_access_token = os.getenv('LINE_CHANNEL_ACCESS_TOKEN')

if channel_secret is None or channel_access_token is None:
    print("⚠️ 警告：無法讀取 LINE_CHANNEL_SECRET 或 LINE_CHANNEL_ACCESS_TOKEN，請檢查 .env 檔案！")
    exit(1)

# 初始化 OpenCC（簡體轉繁體台灣習慣用語）
_opencc_s2t = OpenCC('s2twp')

DetectorFactory.seed = 0

# 本機已安裝的 Argos 語言包：中↔印經英語 pivot，英→中使用直連。
_argos_translations = {
    ("zh", "id"): argos_translate.get_translation_from_codes("zh", "id"),
    ("id", "zh"): argos_translate.get_translation_from_codes("id", "zh"),
    ("en", "zh"): argos_translate.get_translation_from_codes("en", "zh"),
}
_missing_routes = [f"{src}->{dst}" for (src, dst), route in _argos_translations.items() if route is None]
if _missing_routes:
    raise RuntimeError("Argos translation route unavailable: " + ", ".join(_missing_routes))

print("正在初始化 Argos Translate 本地語言包...")
for _route, _warmup_text in [
    (("zh", "id"), "你好"),
    (("id", "zh"), "halo"),
    (("en", "zh"), "hello"),
]:
    _argos_translations[_route].translate(_warmup_text)
print("✅ Argos Translate 本地路由初始化完成。")

# ---------------------------------------------------------
# 翻譯核心邏輯函數（純本地離線，完全不呼叫外部翻譯 API）
# ---------------------------------------------------------
def _argos_translate(text, src_lang, tgt_lang):
    """使用已安裝的 Argos 離線路由翻譯。"""
    t0 = time.perf_counter()
    out = _argos_translations[(src_lang, tgt_lang)].translate(text)
    print(f"[timing] {src_lang}->{tgt_lang} {time.perf_counter() - t0:.2f}s")
    return out

def _translation_route(text):
    """中文走 zh→id；其他文字以語言偵測區分英語與印尼語。"""
    if re.search(r'[\u4e00-\u9fff]', text):
        return "zh", "id"
    try:
        detected = detect(text)
    except LangDetectException:
        detected = "id"
    return ("en" if detected == "en" else "id"), "zh"

def translate_text(text):
    try:
        src_lang, tgt_lang = _translation_route(text)
        if src_lang == "zh":
            print(f"偵測到中文，執行本地翻譯 ({src_lang} -> {tgt_lang}): {text}")
            translated = _argos_translate(text, src_lang, tgt_lang)
            if not translated.strip() or re.search(r'[\u4e00-\u9fff]', translated):
                raise ValueError("Argos output failed Indonesian-language validation")
            return f"🇮🇩 Terjemahan bahasa Indonesia : \n{translated}"

        else:
            print(f"偵測到非中文，執行本地翻譯 ({src_lang} -> {tgt_lang}): {text}")
            translated = _argos_translate(text, src_lang, tgt_lang)
            translated = _opencc_s2t.convert(translated)
            if not translated.strip() or not re.search(r'[\u4e00-\u9fff]', translated):
                raise ValueError("Argos output failed Chinese-language validation")
            return f"🇹🇼 中文翻譯：\n{translated}"

    except Exception as e:
        print(f"翻譯過程發生錯誤: {e}")
        return "抱歉，翻譯小幫手稍微卡住了，請再試一次！"

# ---------------------------------------------------------
# 初始化 Flask 與 LINE Bot 設定
# ---------------------------------------------------------
app = Flask(__name__)
configuration = Configuration(access_token=channel_access_token)
handler = WebhookHandler(channel_secret)


# ---------------------------------------------------------
# Webhook 路由設定
# ---------------------------------------------------------
@app.route("/healthz")
def healthz():
    return "OK", 200


@app.route("/", methods=['POST'])
@app.route("/line-webhook", methods=['POST'])
def callback():
    signature = request.headers.get('X-Line-Signature', '')
    body = request.get_data(as_text=True)

    # 防護：空 body 或無 events 直接回 OK，避免拋 400
    if not body or body.strip() == '':
        return 'OK'
    try:
        parsed = json.loads(body)
        if not parsed.get('events'):
            return 'OK'
    except (json.JSONDecodeError, ValueError):
        pass

    app.logger.info("Request body: " + body)

    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)

    return 'OK'

# ---------------------------------------------------------
# 處理文字訊息的事件
# ---------------------------------------------------------
@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    user_text = event.message.text
    reply_text = translate_text(user_text)

    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)
        line_bot_api.reply_message_with_http_info(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=reply_text)]
            )
        )


if __name__ == "__main__":
    app.run(port=6000)
