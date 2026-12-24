# -*- coding: utf-8 -*-
"""Pan provider abstraction: share-link detection, token, tree, signed URL.

Only the API layer is abstracted — the chunked download / resume / pacing engine
stays completely provider-agnostic. Quark and UC share the same clouddrive API
family; UC's business host is `pc-api.uc.cn` (not `drive.uc.cn`, which serves the
SPA HTML), and its requests carry `pr=UCBrowser` + `Origin: https://drive.uc.cn`.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

PAN_QUARK = "quark"
PAN_UC = "uc"

SHARE_RE = re.compile(
    r"(?:https?://)?(pan\.quark\.cn|drive\.uc\.cn|fast\.uc\.cn)/s/([0-9a-zA-Z]+)")

UC_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
         "Chrome/124.0.0.0 Safari/537.36 UCBrowser/13.4")
MGR_COOKIE = ""


class PanError(Exception):
    pass


def detect_link(text: str):
    """Return (pan, pwd_id, passcode) from a share URL or pasted share blob."""
    t = (text or "").strip()
    m = SHARE_RE.search(t)
    if not m:
        raise PanError("没有识别到夸克 / UC 分享链接（pan.quark.cn/s/… 或 drive.uc.cn/s/…）")
    host, pwd_id = m.group(1).lower(), m.group(2)
    pan = PAN_QUARK if "quark" in host else PAN_UC
    passcode = ""
    m2 = re.search(r"[?&]pwd=([A-Za-z0-9]+)", t)
    if m2:
        passcode = m2.group(1)
    else:
        m3 = re.search(r"(?:提取码|密码|口令)\s*[:：=]?\s*([A-Za-z0-9]{4,8})", t)
        if m3:
            passcode = m3.group(1)
    return pan, pwd_id, passcode


def extract_segments(text: str):
    """Split a pasted blob containing multiple share links into [text segments]."""
    ms = list(SHARE_RE.finditer(text or ""))
    if not ms:
        return [text.strip()] if (text or "").strip() else []
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        seg = text[m.start():end].strip()
        if seg:
            out.append(seg)
    return out


class BaseProvider:
    pan = ""
    label = ""

    def token(self, pwd_id, passcode=""):
        raise NotImplementedError

    def detail(self, pwd_id, stoken, pdir_fid="0", page=1, size=100):
        raise NotImplementedError

    def sign(self, pwd_id, stoken, fid, fid_token):
        raise NotImplementedError

    def build_tree(self, pwd_id, stoken, max_dirs=80, max_depth=6):
        """Recursively walk the share, returning (tree, stats)."""
        from engine import _is_dir
        root = {"fid": "0", "name": "", "dir": True, "children": []}
        stats = {"dirs": 0, "files": 0, "size": 0, "truncated": False}
        queue = [(root, "0", 0)]
        seen = set()
        while queue:
            node, pdir, depth = queue.pop(0)
            if depth > max_depth or stats["dirs"] >= max_dirs:
                stats["truncated"] = True
                continue
            page = 1
            while True:
                lst, total = self.detail(pwd_id, stoken, pdir, page)
                for it in lst:
                    fid = it.get("fid") or ""
                    is_d = _is_dir(it)
                    if fid and not is_d:
                        stats["files"] += 1
                        try:
                            stats["size"] += int(it.get("size") or 0)
                        except Exception:
                            pass
                    elif is_d:
                        stats["dirs"] += 1
                    child = {
                        "fid": fid, "name": it.get("file_name") or it.get("name") or "",
                        "size": int(it.get("size") or 0), "dir": is_d,
                        "mtime": it.get("updated_at") or it.get("created_at") or 0,
                        "share_fid_token": it.get("share_fid_token") or "",
                        "pdir_fid": pdir,
                    }
                    if is_d:
                        child["children"] = []
                        if fid not in seen:
                            seen.add(fid)
                            queue.append((child, fid, depth + 1))
                    node["children"].append(child)
                if page * len(lst) >= total or not lst:
                    break
                page += 1
        return root, stats

    def find_fid_token(self, pwd_id, stoken, pdir_fid, fid):
        if not pdir_fid:
            return ""
        page = 1
        while True:
            lst, total = self.detail(pwd_id, stoken, pdir_fid, page)
            for it in lst:
                if it.get("fid") == fid:
                    return it.get("share_fid_token") or ""
            if page * len(lst) >= total or not lst:
                return ""
            page += 1

    def download_headers(self, cookie=""):
        return {}


class QuarkProvider(BaseProvider):
    pan, label = PAN_QUARK, "夸克网盘"

    def token(self, pwd_id, passcode=""):
        from engine import quark_token
        return quark_token(pwd_id, passcode)

    def detail(self, pwd_id, stoken, pdir_fid="0", page=1, size=100):
        from engine import quark_detail
        return quark_detail(pwd_id, stoken, pdir_fid, page, size)

    def sign(self, pwd_id, stoken, fid, fid_token):
        from engine import quark_sign
        return quark_sign(pwd_id, stoken, fid, fid_token)

    def find_fid_token(self, pwd_id, stoken, pdir_fid, fid):
        from engine import find_fid_token
        return find_fid_token(pwd_id, stoken, pdir_fid, fid)

    def build_tree(self, pwd_id, stoken, max_dirs=80, max_depth=6):
        from engine import build_tree
        return build_tree(pwd_id, stoken, max_dirs, max_depth)


class UCProvider(BaseProvider):
    pan, label = PAN_UC, "UC 网盘"
    API_ROOT = "https://pc-api.uc.cn/1/clouddrive"
    H5_ROOT = "https://drive.uc.cn/1/clouddrive"
    ORIGIN = "https://drive.uc.cn"

    def _headers(self, cookie=""):
        h = {
            "User-Agent": UC_UA,
            "Content-Type": "application/json;charset=UTF-8",
            "Origin": self.ORIGIN,
            "Referer": self.ORIGIN + "/",
            "Accept": "application/json, text/plain, */*",
        }
        if cookie:
            h["Cookie"] = cookie
            m = re.search(r"(?:^|;\s*)ctoken=([^;]+)", cookie)
            if m:
                h["x-csrf-token"] = m.group(1)
        return h

    def _json(self, url, method="GET", body=None, cookie="", timeout=25):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url, data=data, headers=self._headers(cookie), method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            try:
                txt = e.read().decode("utf-8", "replace")[:200]
            except Exception:
                txt = ""
            raise PanError("UC HTTP %s %s" % (e.code, txt))

    def _cookie(self):
        return MGR_COOKIE

    def token(self, pwd_id, passcode=""):
        j = self._json(self.API_ROOT + "/share/sharepage/token?pr=UCBrowser&fr=pc", "POST",
                       {"pwd_id": pwd_id, "passcode": passcode or ""}, self._cookie())
        if j.get("code") != 0:
            raise PanError(j.get("message") or j.get("msg") or "UC token 失败 code=%s" % j.get("code"))
        d = j.get("data") or {}
        return {"stoken": d.get("stoken") or "",
                "title": d.get("title") or "",
                "author": (d.get("author") or {}).get("nick_name") or ""}

    def detail(self, pwd_id, stoken, pdir_fid="0", page=1, size=100):
        qs = urllib.parse.urlencode({
            "pr": "UCBrowser", "fr": "pc", "pwd_id": pwd_id, "stoken": stoken,
            "pdir_fid": pdir_fid, "force": "0", "_page": page, "_size": size,
            "_fetch_banner": "1", "_fetch_share": "1", "_fetch_total": "1",
            "_sort": "file_type:asc,file_name:asc",
        })
        j = self._json(self.API_ROOT + "/share/sharepage/detail?" + qs, cookie=self._cookie())
        if j.get("code") != 0:
            raise PanError(j.get("message") or j.get("msg") or "UC detail 失败 code=%s" % j.get("code"))
        data = j.get("data") or {}
        meta = j.get("metadata") or data.get("metadata") or {}
        return data.get("list") or [], int(meta.get("_total") or 0)

    def sign(self, pwd_id, stoken, fid, fid_token):
        ck = self._cookie()
        # H5 preview endpoint (same family as Quark)
        try:
            qs = urllib.parse.urlencode({
                "fid": fid, "fid_token": fid_token or "", "fr": "h5", "pr": "UCBrowser",
                "pwd_id": pwd_id, "stoken": stoken,
            })
            j = self._json(self.H5_ROOT + "/share/sharepage/rich_text/preview?" + qs, cookie=ck)
            url = (j.get("data") or {}).get("download_url")
            if url:
                return url
        except Exception:
            pass
        # pc-api file/download (supports both list and dict payload shapes)
        j = self._json(self.API_ROOT + "/file/download?pr=UCBrowser&fr=pc", "POST", {
            "pwd_id": pwd_id, "stoken": stoken,
            "fids": [fid], "fids_token": {fid: fid_token or ""},
        }, ck)
        d = j.get("data") or {}
        if isinstance(d, list) and d:
            url = d[0].get("download_url") or d[0].get("url")
            if url:
                return url
        url = d.get("download_url") or d.get("url")
        if url:
            return url
        raise PanError(j.get("message") or j.get("msg") or "UC 签直链失败 code=%s" % j.get("code"))

    def download_headers(self, cookie=""):
        h = {"Referer": self.ORIGIN + "/", "User-Agent": UC_UA}
        if cookie:
            h["Cookie"] = cookie
        return h


_PROVIDERS = {PAN_QUARK: QuarkProvider(), PAN_UC: UCProvider()}


def provider_for(pan: str):
    return _PROVIDERS.get(pan or PAN_QUARK, _PROVIDERS[PAN_QUARK])


def set_uc_cookie(cookie: str):
    global MGR_COOKIE
    MGR_COOKIE = (cookie or "").strip()
