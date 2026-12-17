#!/usr/bin/env python3
"""getkey.py — 自动领一把属于你自己的 1in8b 免费金钥，不用手写邮件。

做的事和手工一模一样，只是交给程序：
  1. 在一个免费邮箱服务（omdaa.com）注册一个随机地址（或复用 --email 的已有地址）
  2. 用这个地址给 api@1in8b.life 发一封一句话的邮件（官方自动回信：一邮箱一把免费金钥）
  3. 等回信（通常几秒），把信里的 k8b_… 写进仓库根 .key（权限 600）
  4. 把邮箱登录信息存进 .one-life-mail.json（600），以后可重取

    python getkey.py                        # 全新申请 → 写入 .key
    python getkey.py --force                # 已有也重新申请（同一把旧钥会失效）
    python getkey.py --email X --password Y # 复用已有邮箱重取/找回

金钥是私人的：本项目从不内置、不外发任何金钥；两个临时文件都已加入 .gitignore。
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://omdaa.com/api/v1"
ASK = "api@1in8b.life"
ROOT = Path(__file__).resolve().parent
KEY_RE = re.compile(r"k8b_[0-9a-f]{32}")


def _call(method: str, path: str, body=None, token: str | None = None, params: dict | None = None) -> dict:
    url = API + path + ("?" + urllib.parse.urlencode(params) if params else "")
    headers = {"Accept": "application/json", "Origin": "https://omdaa.com",
               "Referer": "https://omdaa.com/", "User-Agent": "one-life-getkey/1.0"}
    if token:
        headers["Authorization"] = "Bearer " + token
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
        if path.startswith("/mail/send"):
            headers["X-Mail-Compose-Version"] = "2"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            raw = r.read().decode("utf-8", "replace")
        return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            payload = json.loads(e.read().decode("utf-8", "replace"))
            detail = payload.get("message") or payload.get("error") or ""
        except ValueError:
            pass
        raise RuntimeError(f"{method} {path} → HTTP {e.code} {detail}".strip()) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise RuntimeError(f"连不上 {API}：{e}") from None


def _register(email: str, password: str) -> tuple[str, str]:
    data = _call("POST", "/auth/register", {"email": email, "password": password}).get("data") or {}
    return data["token"], data["primaryMailbox"]["id"]


def _login(email: str, password: str, mailbox_id: str | None) -> tuple[str, str | None]:
    data = _call("POST", "/auth/login", {"email": email, "password": password}).get("data") or {}
    mb = data.get("primaryMailbox") or {}
    return data["token"], mb.get("id") or mailbox_id


def _send(token: str, mailbox_id: str) -> None:
    text = ("Hello, I would like my own free 1in8b Engine API key (one key per address, free plan). "
            "I found the instruction in the API docs: write to api@1in8b.life from the address that should own the key. "
            "Thank you.")
    _call("POST", "/mail/send", {"to": ASK, "subject": "API key request", "text": text, "body": text},
          token=token, params={"mailboxId": mailbox_id})


def _wait_for_key(token: str, timeout: int, interval: float = 2.0) -> str | None:
    """轮询收件箱，找 api@1in8b.life 的回信并取出金钥。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        d = _call("GET", "/mail/messages", token=token, params={"folder": "inbox", "limit": 20})
        for m in (d.get("data") or {}).get("messages") or []:
            frm = m.get("from")
            frm = frm[0].get("email", "") if isinstance(frm, list) and frm else (frm.get("email", "") if isinstance(frm, dict) else str(frm or ""))
            if "1in8b.life" not in frm and not (m.get("subject") or "").lower().startswith("re:"):
                continue
            msg = _call("GET", f"/mail/messages/{m.get('uid')}", token=token, params={"folder": "inbox"}).get("data") or {}
            blob = json.dumps(msg, ensure_ascii=False)
            found = KEY_RE.findall(blob) or KEY_RE.findall(html.unescape(blob))
            if found:
                return found[0]
        time.sleep(interval)
    return None


def _write_private(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)


def mask(key: str) -> str:
    return key[:4] + "…" + key[-4:]


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(prog="getkey.py", description="自动申领你自己的 1in8b 免费金钥并写入 .key")
    ap.add_argument("--out", default=str(ROOT / ".key"), help="金钥写到哪里（默认仓库根 .key）")
    ap.add_argument("--mail-file", default=str(ROOT / ".one-life-mail.json"), help="邮箱登录信息存哪里（600，git 忽略）")
    ap.add_argument("--email", help="复用已有邮箱（omdaa.com）")
    ap.add_argument("--password", help="该邮箱的密码")
    ap.add_argument("--force", action="store_true", help="已有金钥也重新申请")
    ap.add_argument("--timeout", type=int, default=90, help="等回信多少秒（默认 90）")
    args = ap.parse_args(argv)

    out = Path(args.out)
    if out.is_file() and not args.force:
        old = out.read_text(encoding="utf-8").strip()
        if KEY_RE.fullmatch(old):
            print(f"已经有金钥了：{out}（{mask(old)}）。想换一把新的加 --force。")
            return 0

    cred_path = Path(args.mail_file)
    saved = json.loads(cred_path.read_text(encoding="utf-8")) if cred_path.is_file() else {}
    email = args.email or saved.get("email")
    password = args.password or saved.get("password")

    try:
        if email and password:
            token, mailbox_id = _login(email, password, saved.get("mailbox_id"))
            if not mailbox_id:
                raise RuntimeError("登录成功但拿不到邮箱 id；请删掉 .one-life-mail.json 后用 `python getkey.py --force` 重新申请")
            print(f"复用邮箱 {email}，发送申请信给 {ASK} …")
        else:
            email = f"one-life-{secrets.token_hex(4)}@omdaa.com"
            password = secrets.token_urlsafe(18)
            token, mailbox_id = _register(email, password)
            print(f"已注册新邮箱 {email}，发送申请信给 {ASK} …")
        _send(token, mailbox_id)
        _write_private(cred_path, json.dumps({"email": email, "password": password, "mailbox_id": mailbox_id}, indent=1))
        print("等待回信 …")
        key = _wait_for_key(token, args.timeout)
    except RuntimeError as e:
        print(f"自动申领失败：{e}", file=sys.stderr)
        print("可以手动：用任意邮箱给 api@1in8b.life 发一封任意内容的邮件，收到回信后把 k8b_… 写进 .key；"
              f"或稍后重试 `python getkey.py --force`。", file=sys.stderr)
        return 2

    if not key:
        print(f"{args.timeout} 秒内没等到回信。稍后可用同一个邮箱重试：python getkey.py --email {email} --password '<已存在 .one-life-mail.json 中>' --force",
              file=sys.stderr)
        return 2

    _write_private(out, key + "\n")
    print(f"成功：金钥已写入 {out}（{mask(key)}），免费额度 2,000 人生单位/月。")
    print("下一步：python play.py new --country CHN --seed 7 --lang zh")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
