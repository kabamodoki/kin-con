import random

from fastapi import FastAPI

app = FastAPI(title="omikuji-api", version="0.1.0")

_FORTUNES = [
    {
        "fortune": "大吉",
        "message": "今日はすべてがうまくいく日です。積極的に行動しましょう。",
        "lucky_color": "金色",
        "lucky_number": 7,
    },
    {
        "fortune": "吉",
        "message": "着実に前進できる日。焦らず一歩一歩進んでいきましょう。",
        "lucky_color": "青",
        "lucky_number": 3,
    },
    {
        "fortune": "中吉",
        "message": "良いことが少しずつ起きる日。感謝の気持ちを大切に。",
        "lucky_color": "緑",
        "lucky_number": 5,
    },
    {
        "fortune": "小吉",
        "message": "小さな幸せを見つけられる日。細部に目を向けてみましょう。",
        "lucky_color": "白",
        "lucky_number": 1,
    },
    {
        "fortune": "末吉",
        "message": "今は準備の時期。将来のために種をまいておきましょう。",
        "lucky_color": "黄",
        "lucky_number": 9,
    },
    {
        "fortune": "凶",
        "message": "慎重に行動する日。無理はせず、休息を大切に。",
        "lucky_color": "灰色",
        "lucky_number": 4,
    },
    {
        "fortune": "大凶",
        "message": "今日は守りに徹しましょう。じっとしていることが吉。でも必ず好転します。",
        "lucky_color": "紫",
        "lucky_number": 8,
    },
]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/fortune")
def get_fortune():
    return random.choice(_FORTUNES)
