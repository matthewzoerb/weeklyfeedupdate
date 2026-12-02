#!/usr/bin/env python3
"""Email a briefing (markdown file) as HTML + plain text via SMTP.

Env: SMTP_HOST, SMTP_PORT (default 587), SMTP_USER, SMTP_PASSWORD, EMAIL_TO, EMAIL_FROM (default SMTP_USER)
Usage: send_email.py briefings/2026-12-02.md
"""
import os, re, smtplib, ssl, sys
from email.message import EmailMessage
import markdown


def build_message(path, to, sender):
    md = open(path, encoding="utf-8").read()
    date = re.search(r"(\d{4}-\d{2}-\d{2})", os.path.basename(path))
    body_html = markdown.markdown(md, extensions=["extra", "sane_lists"])
    html = ("<html><body style=\"font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;max-width:760px;line-height:1.45\">"
            + body_html + "</body></html>")
    msg = EmailMessage()
    msg["Subject"] = f"Weekly research briefing {date.group(1) if date else ''}".strip()
    msg["From"], msg["To"] = sender, to
    msg.set_content(md)
    msg.add_alternative(html, subtype="html")
    return msg


def main():
    path = sys.argv[1]
    user, pw = os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"]
    host, port = os.environ["SMTP_HOST"], int(os.environ.get("SMTP_PORT") or 587)
    to = os.environ.get("EMAIL_TO") or "Matthew.zoerb@berkeley.edu"
    msg = build_message(path, to, os.environ.get("EMAIL_FROM") or user)
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=60) as s:
            s.login(user, pw); s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=60) as s:
            s.starttls(context=ctx); s.login(user, pw); s.send_message(msg)
    print(f"sent to {to}")


if __name__ == "__main__":
    main()
