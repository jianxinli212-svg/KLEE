# -*- coding: utf-8 -*-
"""Trace the orange clover from the Klee reference image into icon.png + icon.ico (pure stdlib + GDI+)."""
import ctypes, colorsys, math, struct, zlib

REF = r"C:\Users\Administrator\.workbuddy-ai\clipboard-images\clipboard-2026-12-24T13-11-01-020Z-3119abb8.jpg"

# palette (Klee: cocoa brown / coral orange / cream)
BG_A = (0xFF, 0x8C, 0x52)
BG_B = (0xE6, 0x48, 0x1E)
BORDER = (0xFF, 0xCB, 0xA6)
CLOVER_A = (0xFF, 0xFF, 0xFA)
CLOVER_B = (0xFF, 0xEC, 0xD8)

gdip = ctypes.windll.gdiplus
class StartupInput(ctypes.Structure):
    _fields_ = [("ver", ctypes.c_uint32), ("dbg", ctypes.c_void_p),
                ("suppress_bg", ctypes.c_int), ("suppress_ext", ctypes.c_int)]
class Rect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int), ("w", ctypes.c_int), ("h", ctypes.c_int)]
class BitmapData(ctypes.Structure):
    _fields_ = [("Width", ctypes.c_uint), ("Height", ctypes.c_uint), ("Stride", ctypes.c_int),
                ("PixelFormat", ctypes.c_int), ("Scan0", ctypes.c_void_p), ("Reserved", ctypes.c_void_p)]
_tok = ctypes.c_void_p()
_si = StartupInput(); _si.ver = 1
gdip.GdiplusStartup(ctypes.byref(_tok), ctypes.byref(_si), None)

def load_bgra(path):
    bmp = ctypes.c_void_p()
    if gdip.GdipCreateBitmapFromFile(ctypes.c_wchar_p(path), ctypes.byref(bmp)) != 0:
        raise RuntimeError("load failed")
    w = ctypes.c_int(); h = ctypes.c_int()
    gdip.GdipGetImageWidth(bmp, ctypes.byref(w)); gdip.GdipGetImageHeight(bmp, ctypes.byref(h))
    W, H = w.value, h.value
    bd = BitmapData(); r = Rect(0, 0, W, H)
    gdip.GdipBitmapLockBits(bmp, ctypes.byref(r), 1, 0x26200A, ctypes.byref(bd))
    stride = bd.Stride
    raw = ctypes.string_at(bd.Scan0, stride * H)
    gdip.GdipBitmapUnlockBits(bmp, ctypes.byref(bd)); gdip.GdipDisposeImage(bmp)
    return W, H, stride, raw

def smoothstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)

def orange_alpha(r, g, b):
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    hd = h * 360.0
    hue = smoothstep(2.0, 7.0, hd) * (1.0 - smoothstep(24.0, 34.0, hd))
    sat = smoothstep(0.20, 0.42, s)
    val = smoothstep(0.68, 0.85, v)
    return hue * sat * val

def rrect_sdf(x, y, hw, hh, r):
    qx = abs(x) - (hw - r); qy = abs(y) - (hh - r)
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r

def blend(dst, src, a):
    a = max(0.0, min(1.0, a))
    return tuple(int(round(dst[i] * (1 - a) + src[i] * a)) for i in range(3))

def lerp(a, b, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(a[i] * (1 - t) + b[i] * t)) for i in range(3))

def png_chunk(tag, data):
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)

def make_png(rgba, n):
    raw = bytearray()
    for y in range(n):
        raw.append(0); raw += rgba[y*n*4:(y+1)*n*4]
    ihdr = struct.pack(">IIBBBBB", n, n, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr)
            + png_chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + png_chunk(b"IEND", b""))

def downsample(rgba, n, m):
    out = bytearray(m*m*4); k = n/m
    for y in range(m):
        for x in range(m):
            r=g=b=a=cnt=0.0
            for yy in range(int(y*k), int((y+1)*k)):
                for xx in range(int(x*k), int((x+1)*k)):
                    o=(yy*n+xx)*4; al=rgba[o+3]
                    r+=rgba[o]*al; g+=rgba[o+1]*al; b+=rgba[o+2]*al; a+=al; cnt+=1
            o=(y*m+x)*4
            if a>0:
                out[o]=min(255,int(round(r/a))); out[o+1]=min(255,int(round(g/a)))
                out[o+2]=min(255,int(round(b/a))); out[o+3]=int(round(a/cnt))
    return bytes(out)

def make_ico(pngs):
    n=len(pngs); header=struct.pack("<HHH",0,1,n); offset=6+16*n; entries=b""; blobs=b""
    for size,data in pngs:
        w=0 if size==256 else size; h=w
        entries+=struct.pack("<BBBBHHII",w,h,0,0,1,32,len(data),offset)
        blobs+=data; offset+=len(data)
    return header+entries+blobs

# ---- locate clover bbox in reference ----
W, H, stride, raw = load_bgra(REF)
cx0, cy0, cx1, cy1 = int(W*0.15), int(H*0.21), int(W*0.29), int(H*0.36)
minx, miny, maxx, maxy = 10**9, 10**9, -1, -1
for y in range(cy0, cy1):
    for x in range(cx0, cx1):
        o = y*stride + x*4
        if orange_alpha(raw[o+2], raw[o+1], raw[o]) > 0.45:
            minx = min(minx, x); maxx = max(maxx, x)
            miny = min(miny, y); maxy = max(maxy, y)
print("clover bbox:", minx, miny, maxx, maxy, "size", maxx-minx, maxy-miny)
gcx = (minx + maxx) / 2.0; gcy = (miny + maxy) / 2.0
bw = maxx - minx; bh = maxy - miny

# precompute a soft alpha grid around the clover, then gaussian-blur it to kill JPEG noise/stairs
gx0, gy0 = minx - 8, miny - 8
gx1, gy1 = maxx + 9, maxy + 9
gw, gh = gx1 - gx0, gy1 - gy0
grid = [[orange_alpha(raw[(gy0+y)*stride + (gx0+x)*4 + 2],
                      raw[(gy0+y)*stride + (gx0+x)*4 + 1],
                      raw[(gy0+y)*stride + (gx0+x)*4]) for x in range(gw)] for y in range(gh)]

def blur2(g, w, h):
    k = [1, 2, 1]
    tmp = [[0.0]*w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            s = wt = 0.0
            for dx in (-1, 0, 1):
                xx = x + dx
                if 0 <= xx < w:
                    s += g[y][xx]*k[dx+1]; wt += k[dx+1]
            tmp[y][x] = s / wt
    out = [[0.0]*w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            s = wt = 0.0
            for dy in (-1, 0, 1):
                yy = y + dy
                if 0 <= yy < h:
                    s += tmp[yy][x]*k[dy+1]; wt += k[dy+1]
            out[y][x] = s / wt
    return out

grid = blur2(blur2(grid, gw, gh), gw, gh)

def sample_alpha(rx, ry):
    # bilinear interpolation in the smoothed grid
    fx, fy = rx - gx0, ry - gy0
    if fx < 0 or fx >= gw-1 or fy < 0 or fy >= gh-1:
        return 0.0
    x0, y0 = int(fx), int(fy)
    tx, ty = fx - x0, fy - y0
    v00 = grid[y0][x0]; v10 = grid[y0][x0+1]
    v01 = grid[y0+1][x0]; v11 = grid[y0+1][x0+1]
    return (v00*(1-tx)*(1-ty) + v10*tx*(1-ty) + v01*(1-tx)*ty + v11*tx*ty)

def shade_icon(n, ss=6):
    out = bytearray(n*n*4)
    target_half = 0.73
    scale = min(target_half*2.0/bw, target_half*2.0/bh)  # norm units per ref pixel
    inv = 1.0/(ss*ss)
    for py in range(n):
        for px in range(n):
            cr=cg=cb=ca=0.0
            for sy in range(ss):
                for sx in range(ss):
                    x = ((px+(sx+0.5)/ss)/n)*2.0-1.0
                    y = ((py+(sy+0.5)/ss)/n)*2.0-1.0
                    col=None
                    sdf = rrect_sdf(x,y,0.965,0.965,0.27)
                    if sdf<=0.0:
                        t=(x+y+2.0)/4.0
                        col=lerp(BG_A,BG_B,t)
                        if sdf>-0.03:
                            col=blend(col,BORDER,max(0.0,min(1.0,(sdf+0.03)/0.03))*0.55)
                        rx = gcx + x/scale
                        ry = gcy + y/scale
                        a = sample_alpha(rx, ry)
                        if a>0.01:
                            t2=(x+y+1.5)/3.0
                            col=blend(col, lerp(CLOVER_A,CLOVER_B,t2), a)
                    if col is not None:
                        cr+=col[0]; cg+=col[1]; cb+=col[2]; ca+=255.0
            o=(py*n+px)*4
            if ca>0:
                cov=ca*inv/255.0
                out[o]=int(round(cr*inv/cov)); out[o+1]=int(round(cg*inv/cov))
                out[o+2]=int(round(cb*inv/cov)); out[o+3]=int(round(ca*inv))
    return bytes(out)

if __name__=="__main__":
    N=256
    base=shade_icon(N,ss=6)
    open("web/icon.png","wb").write(make_png(base,N))
    sizes=[256,128,64,48,32,16]
    ico=[(s, make_png(base if s==N else downsample(base,N,s), s)) for s in sizes]
    open("icon.ico","wb").write(make_ico(ico))
    print("wrote traced web/icon.png and icon.ico", sizes)
    gdip.GdiplusShutdown(_tok)
