#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
בונה מחדש את גרסת ה-PowerPoint וה-PDF של המצגת, מתוך index.html עצמו.

למה הקובץ הזה קיים
------------------
ה-pptx הוא 38 צילומי מסך של המצגת החיה — אין בו טקסט חי, ולכן
אי אפשר לתקן בו מילה. כל תיקון באתר מחייב ייצוא מחדש.
הסקריפט שעשה את זה בפעם הקודמת לא נשמר, וב-17.12.2026 היה צריך
לבנות אותו מאפס. הפעם הוא בריפו.

איך זה עובד
-----------
index.html מכיר `?cap=N` (N=1..38): מצב ייצוא שמצייר פריים בודד
בלי אף טיימר ובלי אנימציה. Chrome מצלם כל פריים ב-1920x1080,
והתמונות נדחפות חזרה לתוך ה-pptx הקיים — רק קבצי התמונה מוחלפים,
ה-XML, סדר השקפים וכפתורי הבית נשארים בדיוק כפי שהם.
כך הרצף שגור מכיר לא משתנה.

הרצה:  python3 export/build.py
"""

import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import zipfile

REPO   = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
FRAMES = 38
W, H   = 1920, 1080

PPTX = [
    os.path.join(REPO, "gur-presentation.pptx"),
    os.path.join(REPO, "מצגת גור — פנדלים ותורת המשחקים.pptx"),
]
PDF = os.path.join(REPO, "gur-penalties-game-theory.pdf")


def free_port():
    for p in range(8870, 8990):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    sys.exit("לא נמצא פורט פנוי")


def shoot(port, outdir):
    """מצלם את 38 הפריימים ומחזיר את רשימת הנתיבים, לפי הסדר."""
    paths = []
    for n in range(1, FRAMES + 1):
        out = os.path.join(outdir, "f%02d.png" % n)
        subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars",
             "--force-device-scale-factor=1", "--window-size=%d,%d" % (W, H),
             "--virtual-time-budget=6000", "--screenshot=" + out,
             "http://127.0.0.1:%d/index.html?cap=%d" % (port, n)],
            capture_output=True)
        if not os.path.exists(out):
            sys.exit("פריים %d לא צולם" % n)
        paths.append(out)
        print("  פריים %2d/%d" % (n, FRAMES), end="\r", flush=True)
    print()
    return paths


def slide_media(zf):
    """מחזיר את שמות קבצי התמונה לפי סדר השקפים האמיתי במצגת."""
    pres  = zf.read("ppt/presentation.xml").decode("utf8")
    prels = zf.read("ppt/_rels/presentation.xml.rels").decode("utf8")
    rid2t = dict(re.findall(r'Id="([^"]+)"[^>]*Target="([^"]+)"', prels))
    order = re.findall(r'<p:sldId[^>]*r:id="([^"]+)"', pres)

    media = []
    for rid in order:
        slide = rid2t[rid].lstrip("/")
        if not slide.startswith("ppt/"):
            slide = "ppt/" + slide
        name  = os.path.basename(slide)
        srels = zf.read("ppt/slides/_rels/%s.rels" % name).decode("utf8")
        imgs  = re.findall(r'Target="\.\./(media/[^"]+)"', srels)
        if len(imgs) != 1:
            sys.exit("שקף %s: ציפיתי לתמונה אחת, מצאתי %d" % (name, len(imgs)))
        media.append("ppt/" + imgs[0])
    return media


def rebuild_pptx(src, jpegs):
    """מחליף את התמונות בתוך ה-pptx ומשאיר כל שאר בית כפי שהוא."""
    with zipfile.ZipFile(src) as zf:
        media = slide_media(zf)
        if len(media) != FRAMES:
            sys.exit("ה-pptx מכיל %d שקפים, לא %d" % (len(media), FRAMES))
        entries = [(i, zf.read(i.filename)) for i in zf.infolist()]

    swap = dict(zip(media, jpegs))
    tmp  = src + ".new"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as out:
        for info, data in entries:
            if info.filename in swap:
                with open(swap[info.filename], "rb") as fh:
                    data = fh.read()
            out.writestr(info, data)
    os.replace(tmp, src)
    return len(swap)


def main():
    from PIL import Image

    port = free_port()
    srv  = subprocess.Popen(
        [sys.executable, "-m", "http.server", str(port), "--directory", REPO],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tmp = tempfile.mkdtemp(prefix="deckshots-")
    try:
        time.sleep(1.5)
        print("מצלם 38 פריימים מ-%s" % REPO)
        pngs = shoot(port, tmp)

        jpegs, pages = [], []
        for p in pngs:
            im = Image.open(p).convert("RGB")
            if im.size != (W, H):
                sys.exit("%s יצא בגודל %s" % (os.path.basename(p), im.size))
            j = p[:-4] + ".jpg"
            im.save(j, "JPEG", quality=90, subsampling=0, optimize=True)
            jpegs.append(j)
            pages.append(im)

        for f in PPTX:
            if os.path.exists(f):
                print("מחליף %d תמונות ב-%s" % (rebuild_pptx(f, jpegs),
                                                os.path.basename(f)))

        pages[0].save(PDF, "PDF", save_all=True, append_images=pages[1:],
                      resolution=96)
        print("נבנה %s" % os.path.basename(PDF))
    finally:
        srv.terminate()
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
