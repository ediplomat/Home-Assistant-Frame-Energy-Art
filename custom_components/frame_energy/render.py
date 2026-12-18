"""Deterministic live values over a clean Tuscan background."""
from pathlib import Path
from datetime import datetime
import functools
import math
import os
import tempfile
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

# INK and LABEL mark two depths of text while drawing. The final colour is not
# fixed: each letter takes the colour of the painting right behind it, darkened
# (see PRIMARY_DEPTH / SECONDARY_DEPTH), so the text works on any background.
INK = "#574f3c"
GREEN = "#526846"
GOLD = "#c9ab74"  # muted, so the sun icon does not outshine the painting
# Darker than the sky so clouds stay readable on warm backgrounds yet look painted.
CLOUD = "#8a8678"
RIGHT_EDGE = 1900
# Shipped inside the integration, so HACS users have a picture from the start.
BUILTIN_BACKGROUND = Path(__file__).parent / "backgrounds" / "tuscan_background.jpg"
# A soft warm glow behind the text keeps it readable on a bright sky
# without a box, so the forecast no longer looks like a phone widget.
GLOW = (246, 236, 212)
GLOW_STRENGTH = 0.3
PRIMARY_DEPTH = 0.58  # numbers: a little lighter than half the painting behind them
SECONDARY_DEPTH = 0.66  # labels and monograms: closer to the painting
UNIT_SCALE = 0.62  # "%" and "kW" next to a number
QUIET = "#6f6c5c"  # softer than INK, for the optional update time
LABEL = "#857a62"  # lighter tone for labels and monograms, so the numbers lead
LABEL_DEFAULTS = {
    "vehicle1_name": "Tesla",
    "vehicle1_letter": "T",
    "vehicle2_name": "Hyundai IONIQ 6",
    "vehicle2_letter": "H",
    "location_name": "Local weather",
}
WEATHER_NAMES = {"cloudy":"Cloudy", "partlycloudy":"Partly cloudy", "sunny":"Sunny", "clear-night":"Clear night", "rainy":"Rain", "pouring":"Heavy rain", "lightning-rainy":"Thunderstorms", "lightning":"Thunderstorms", "snowy":"Snow", "snowy-rainy":"Sleet", "fog":"Fog", "windy":"Windy", "windy-variant":"Windy", "exceptional":"Weather alert"}

def finite(value):
    try:
        value = float(value)
        return value if math.isfinite(value) else None
    except (ValueError, TypeError):
        return None

def numeric(snapshot, key, power=False):
    item = snapshot.get(key) or {}
    value = finite(item.get("state"))
    if value is not None and power:
        unit = item.get("attributes", {}).get("unit_of_measurement")
        if unit == "W":
            value /= 1000
        elif unit != "kW":
            return None
    if not power and value is not None and not 0 <= value <= 100:
        return None
    return value

def power_text(value):
    return "—" if value is None else f"{value:.2f} kW"

def percent_text(value):
    return "—" if value is None else f"{value:.0f}%"

# EB Garamond: a book serif, light enough to sit in the painting. Its letters are
# smaller than DejaVu's at the same size, so sizes in this file are scaled up.
BUNDLED_FONT = Path(__file__).parent / "fonts" / "EBGaramond.ttf"
BUNDLED_SCALE = 1.15


@functools.lru_cache(maxsize=None)
def load_font(size, path=""):
    """The bundled EB Garamond, or the user's own font file when ``path`` is set."""
    if path:
        try:
            return ImageFont.truetype(str(path), int(size))
        except OSError:
            pass  # missing or unreadable: fall back to the bundled font
    if BUNDLED_FONT.is_file():
        return ImageFont.truetype(str(BUNDLED_FONT), int(size * BUNDLED_SCALE))
    candidates = ["/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "/usr/share/fonts/TTF/DejaVuSerif.ttf", "/usr/share/fonts/dejavu/DejaVuSerif.ttf", "/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf", "/usr/share/fonts/liberation/LiberationSerif-Regular.ttf"]
    for path in candidates:
        if Path(path).is_file():
            return ImageFont.truetype(path, size)
    # Pillow's bundled font fallback scales to the requested size.
    return ImageFont.load_default(size=size)

def draw_weather(d, cx, cy, condition, scale=1):
    s = scale
    def cloud(x, y):
        fill = CLOUD
        for a,b,r in [(x-19*s,y,18*s),(x,y-9*s,24*s),(x+23*s,y+1*s,17*s)]:
            d.ellipse((a-r,b-r,a+r,b+r),fill=fill)
        d.rounded_rectangle((x-31*s,y,x+32*s,y+18*s),radius=9*s,fill=fill)
    def sun(x,y):
        r=18*s
        d.ellipse((x-r,y-r,x+r,y+r),fill=GOLD)
        for i in range(8):
            a=i*math.pi/4
            d.line((x+25*s*math.cos(a),y+25*s*math.sin(a),x+33*s*math.cos(a),y+33*s*math.sin(a)),fill=GOLD,width=max(2,int(3*s)))
    if condition in ("sunny",):
        sun(cx,cy)
    elif condition == "clear-night":
        d.ellipse((cx-22*s,cy-22*s,cx+22*s,cy+22*s),fill=GOLD)
        d.ellipse((cx-9*s,cy-27*s,cx+30*s,cy+12*s),fill="#e7d5b3")
    elif condition in WEATHER_NAMES:
        if condition == "partlycloudy":
            sun(cx+15*s,cy-13*s)
        cloud(cx,cy)
        if condition in ("rainy","pouring","lightning-rainy","snowy-rainy"):
            for x in (-16,0,16):
                d.line((cx+x*s,cy+27*s,cx+(x-5)*s,cy+38*s),fill="#7b8c8e",width=max(2,int(3*s)))
        if condition == "snowy":
            for x in (-16,0,16):
                d.text((cx+x*s,cy+27*s),"*",font=load_font(int(20*s)),fill=INK,anchor="mm")
    else:
        d.text((cx,cy),"—",font=load_font(int(32*s)),fill=INK,anchor="mm")

# How dark the watercolour wash inside a forecast cloud is: rain is heavier.
WASH = {"cloudy": 120, "partlycloudy": 105, "fog": 95, "windy": 105, "windy-variant": 105,
        "snowy": 115, "snowy-rainy": 160, "rainy": 175, "pouring": 200,
        "lightning": 215, "lightning-rainy": 215, "exceptional": 200}
SUN_WASH = 215
DARK_WASH = 1.45  # "darker brush" forecast clouds
SUN = "#bd9148"  # deeper than GOLD: this sun is tiny and must hold against a golden sky
ICON_SMOOTH = 4  # icons are drawn this many times larger, then reduced: smooth edges


def outline_weather(layer, cx, cy, condition, scale=1, alpha=170, paint=None, style="brush"):
    """Forecast icon made of soft brush strokes, with no outline.

    Clouds are a wash on the text layer, so they take the painting's colour
    and are darker for rain. The sun is muted gold, painted on ``paint``.
    Returns False for an unknown condition.
    """
    if condition not in WEATHER_NAMES:
        return False
    half=math.ceil(62*scale)
    k=ICON_SMOOTH
    s=scale*k
    c0=half*k  # centre of the enlarged tile
    w=max(k,round(2.4*s))
    def blank():
        return Image.new("L",(2*c0,2*c0),0)
    cloud_m, sun_m, lines = blank(), blank(), blank()
    c, u, l = ImageDraw.Draw(cloud_m), ImageDraw.Draw(sun_m), ImageDraw.Draw(lines)
    def cloud(x,y):
        for a,b,r in [(x-19*s,y,18*s),(x,y-9*s,24*s),(x+23*s,y+1*s,17*s)]:
            c.ellipse((a-r,b-r,a+r,b+r),fill=255)
        c.rounded_rectangle((x-31*s,y,x+32*s,y+18*s),radius=9*s,fill=255)
    def sun(x,y,r):
        r*=s; u.ellipse((x-r,y-r,x+r,y+r),fill=255)
        for i in range(8):
            a=i*math.pi/4
            u.line((x+(r+5*s)*math.cos(a),y+(r+5*s)*math.sin(a),x+(r+12*s)*math.cos(a),y+(r+12*s)*math.sin(a)),fill=255,width=w)
    if condition=="sunny":
        sun(c0,c0,17)
    elif condition=="clear-night":
        u.ellipse((c0-20*s,c0-20*s,c0+20*s,c0+20*s),fill=255)
        u.ellipse((c0-6*s,c0-26*s,c0+28*s,c0+8*s),fill=0)
    else:
        if condition=="partlycloudy":
            sun(c0+21*s,c0-22*s,15)
        cloud(c0-(5*s if condition=="partlycloudy" else 0),c0+(3*s if condition=="partlycloudy" else 0))
        if condition in ("rainy","pouring","lightning-rainy","snowy-rainy"):
            for x in (-14,0,14):
                l.line((c0+x*s,c0+28*s,c0+(x-4)*s,c0+37*s),fill=255,width=w)
        if condition == "snowy":
            for x in (-14,0,14):
                l.ellipse((c0+(x-2)*s,c0+29*s,c0+(x+2)*s,c0+33*s),fill=255)
        if condition in ("lightning","lightning-rainy"):
            l.line((c0+2*s,c0+20*s,c0-3*s,c0+30*s,c0+3*s,c0+30*s,c0-2*s,c0+40*s),fill=255,width=w)
    # The cloud stands in front: the sun is hidden where the cloud is.
    sun_m=ImageChops.subtract(sun_m,cloud_m)
    lines=ImageChops.subtract(lines,cloud_m)
    cloud_m, sun_m, lines = (m.reduce(k) for m in (cloud_m, sun_m, lines))
    left, top = round(cx)-half, round(cy)-half
    brush=_brush(layer.size).crop((left,top,left+2*half,top+2*half))
    if style=="outline":
        # A thin line round the cloud and only a light wash inside: clearer on busy pictures.
        ring=ImageChops.subtract(cloud_m,cloud_m.filter(ImageFilter.MinFilter(2*max(1,round(1.6*scale))+1)))
        wash=ImageChops.multiply(cloud_m,brush).point(lambda v:v*WASH.get(condition,0)//(3*255))
        lines=ImageChops.lighter(lines,ring)
    else:
        soft=cloud_m.filter(ImageFilter.GaussianBlur(max(1.2,2.4*scale)))
        strength=DARK_WASH if style=="brush_dark" else 1.0
        wash=ImageChops.multiply(soft,brush).point(lambda v:min(255,int(v*WASH.get(condition,0)*strength/255)))
    shape=ImageChops.lighter(lines.point(lambda v:v*alpha//255),wash)
    ink=Image.new("RGBA",shape.size,INK)
    ink.putalpha(shape)
    layer.alpha_composite(ink,(max(left,0),max(top,0)),(max(-left,0),max(-top,0)))
    if paint is not None:
        gold=ImageChops.multiply(sun_m.filter(ImageFilter.GaussianBlur(0.6)),brush)
        paint.paste(Image.new("RGB",shape.size,SUN),(left,top),gold.point(lambda v:v*SUN_WASH//255))
    return True


@functools.lru_cache(maxsize=4)
def _brush(size):
    """Streaky texture, like dry brush strokes: wide noise stretched sideways."""
    import random
    rnd=random.Random(7)
    small=Image.new("L",(size[0]//24,size[1]//4))
    small.putdata([rnd.randint(150,255) for _ in range(small.width*small.height)])
    return small.resize(size,Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(1.2))


def _lum(colour):
    return Image.new("RGB",(1,1),colour).convert("L").getpixel((0,0))


def column_width(x, width=245):
    """Keep centred text inside the frame: never wider than twice the gap to the edge."""
    return min(width, 2 * (RIGHT_EDGE - x))

CARS = (("tesla", "vehicle1", 68), ("hyundai", "vehicle2", 52))  # key, label prefix, monogram size
FIVE_COLUMNS = [710, 990, 1270, 1540, 1800]  # the original layout with two cars
COLUMN_GAP = 280
COLUMN_CENTRE = 1255  # middle of the original row


def column_positions(count):
    """Two cars keep the original layout; with fewer cars the row is centred."""
    if count == len(FIVE_COLUMNS):
        return list(FIVE_COLUMNS)
    first = COLUMN_CENTRE - COLUMN_GAP * (count - 1) / 2
    return [round(first + COLUMN_GAP * i) for i in range(count)]


# How strongly the painting's brush strokes show inside the letters.
# 0 = flat colour (as in 1.4.4); 6 is easy to see from close, not from the sofa.
LETTER_TEXTURE = 3


def _strokes(im, strength):
    """Relief of the paint: 128 is flat, lighter and darker are the strokes."""
    grey=im.convert("L")
    flat=grey.filter(ImageFilter.GaussianBlur(5))
    return ImageChops.subtract(grey,flat,scale=1/strength,offset=128).point(lambda v:min(200,max(70,v)))


# "Fit to your own picture" settings. The defaults are the look the integration
# was designed with; each choice only moves or tunes what is already there.
STYLE_DEFAULTS = {
    # Where things are, in percent of the picture (0 = left/top, 100 = right/bottom).
    "date_x": 3.9, "date_y": 18.9, "show_date": True,   # top-left corner of the date
    "row_y": 6.9,                                       # top of the row of icons and values
    "weather_x": 88.5, "weather_y": 35.9,               # centre of the temperature
    "icon_size": "normal",    # small | normal | large: house, battery, sun, car letters
    "number_size": "normal",  # small | normal | large: kW, %, temperature
    "tone": "normal",         # normal | darker | lighter | light (light text for dark pictures)
    "glow": "soft",           # none | soft | strong
    "font": "",               # empty = bundled EB Garamond, or a path to a .ttf/.otf file
    "forecast_icons": "brush",  # brush | brush_dark | outline
}
SIZES = {"small": 0.85, "normal": 1.0, "large": 1.18}
ICON_SCALE = 0.85  # house, battery and sun were too tall next to the numbers
VALUE_SIZE = 43    # kW and %
TEMP_SIZE = 54     # current temperature
# Size of each block around its anchor, so a moved block always stays inside the picture.
ROW_EXTENT = (75, 320)          # top and bottom of the row, at the default place
WEATHER_EXTENT = (-195, 205, -40, 255)  # left, right, top, bottom from the temperature centre
DATE_EXTENT = (485, 75)         # width, height incl. the optional update time above it
TONES = {"normal": (PRIMARY_DEPTH, SECONDARY_DEPTH), "darker": (0.36, 0.56), "lighter": (0.62, 0.80), "light": (0.32, 0.50)}
GLOWS = {"none": 0.0, "soft": GLOW_STRENGTH, "strong": 0.55}
SHADOW = (24, 21, 16)  # behind light text on a dark picture


def render(background, output, snapshot, forecast, now, labels=None, cars=None, show_update_time=False, style=None):
    """``cars`` lists the enabled car keys ("tesla", "hyundai"); None means both.

    An empty ``background`` uses the built-in painting. ``show_update_time``
    adds a small "Updated HH:MM" under the date (off by default: the picture
    should look like a painting, not a screen).
    """
    st={**STYLE_DEFAULTS,**{k:v for k,v in (style or {}).items() if v not in (None,"")}}
    if style and style.get("font"):
        st["font"]=style["font"]
    font_path=st["font"]
    def F(size):
        return load_font(int(size),font_path)
    def clamp(v,lo,hi):
        return max(lo,min(hi,v))
    def pct(key):
        try:
            return float(st[key])
        except (TypeError,ValueError):
            return float(STYLE_DEFAULTS[key])
    row_dy=clamp(round(pct("row_y")*10.8)-ROW_EXTENT[0],-ROW_EXTENT[0]+8,1072-ROW_EXTENT[1])
    wx=clamp(round(pct("weather_x")*19.2),8-WEATHER_EXTENT[0],1912-WEATHER_EXTENT[1])
    wy=clamp(round(pct("weather_y")*10.8),8-WEATHER_EXTENT[2],1072-WEATHER_EXTENT[3])
    def RY(y):  # y of the row of values
        return y+row_dy
    def WX(x):  # x of the weather block (designed around a temperature centre at 1700)
        return x-1700+wx
    def WY(y):
        return y-388+wy
    isz=ICON_SCALE*SIZES.get(st["icon_size"],1.0)
    nsz=SIZES.get(st["number_size"],1.0)
    labels = {**LABEL_DEFAULTS, **{k: v for k, v in (labels or {}).items() if v}}
    enabled = [car for car in CARS if cars is None or car[0] in cars]
    with Image.open(background or BUILTIN_BACKGROUND) as source:
        im = ImageOps.fit(source.convert("RGB"), (1920,1080), method=Image.Resampling.LANCZOS)
    d = ImageDraw.Draw(im)
    # Text goes on its own layer, so a soft glow can be painted under it at the end.
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
    td = ImageDraw.Draw(layer)
    def text(x,y,value,size=26,anchor="mm",fill=INK,max_width=None):
        size=int(size)
        while max_width and size>16 and td.textbbox((0,0),str(value),font=F(size))[2]>max_width:
            size-=1
        td.text((x,y),str(value),font=F(size),fill=fill,anchor=anchor)
    def value_with_unit(x,y,number,unit,size):
        """The number leads; its unit is smaller and lighter, on the same baseline."""
        size=int(size)
        usize=int(size*UNIT_SCALE)
        nw=td.textlength(number,font=F(size))
        uw=td.textlength(unit,font=F(usize))
        start=x-(nw+uw)/2
        base=y+td.textbbox((0,0),"0",font=F(size),anchor="lm")[3]
        td.text((start,base),number,font=F(size),fill=INK,anchor="ls")
        td.text((start+nw,base),unit,font=F(usize),fill=LABEL,anchor="ls")
    if st["show_date"] not in (False,"false","off"):
        # Between the numbers and the labels in tone, so it belongs to the picture like they do.
        dx=clamp(round(pct("date_x")*19.2),8,1912-DATE_EXTENT[0])
        dy=clamp(round(pct("date_y")*10.8),8+DATE_EXTENT[1]-40,1072-40)
        text(dx,dy,f"{now:%A}, {now.day} {now:%B %Y}",27,"lt",fill=QUIET,max_width=DATE_EXTENT[0])
        if show_update_time:
            text(dx,dy-52,f"Updated {now:%H:%M}",22,"lt",fill=QUIET)  # above the date
    names=[("Solar generation","solar"),("Home consumption","home"),("Home battery","battery")]
    names+=[(labels[f"{prefix}_name"],key) for key,prefix,_ in enabled]
    xs=column_positions(len(names))
    columns=[(x,label,key) for x,(label,key) in zip(xs,names)]
    sx,hx,bx=xs[:3]
    # Simple icons are drawn by code so their meaning never changes with data.
    k=isz
    cy=RY(126)  # middle of the icons, close above the numbers
    def P(x,y):  # a point of an icon drawn around (x, cy), scaled
        return (x[0]+x[1]*k, cy+y*k)
    lw=max(2,round(4*k))
    draw_weather(d,sx,cy,"sunny",1.15*k)
    td.line([P((hx,-30),-2),P((hx,0),-28),P((hx,30),-2)],fill=LABEL,width=lw,joint="curve")
    td.line([P((hx,-21),-8),P((hx,-21),26),P((hx,21),26),P((hx,21),-8)],fill=LABEL,width=lw,joint="curve")
    td.line([P((hx,-6),26),P((hx,-6),8),P((hx,6),8),P((hx,6),26)],fill=LABEL,width=max(2,round(3*k)))
    # The battery is a little shorter than before, so it does not look stretched.
    td.rounded_rectangle((*P((bx,-18),-24),*P((bx,18),28)),radius=max(2,round(4*k)),outline=LABEL,width=lw)
    td.rectangle((*P((bx,-6),-30),*P((bx,6),-25)),fill=LABEL)
    b=numeric(snapshot,"battery")
    if b is not None:
        top=cy+(22-int(40*b/100))*k
        d.rectangle((bx-12*k,top,bx+12*k,cy+22*k),fill=GREEN)
    # Monograms instead of brand logos: recognisable, but the picture stays a painting.
    for x,(key,prefix,size) in zip(xs[3:],enabled):
        text(x,RY(126),labels[f"{prefix}_letter"][:2],58*isz,fill=LABEL)
    for index,(x,label,key) in enumerate(columns):
        value=numeric(snapshot,key,power=key in ("solar","home"))
        if value is None:
            text(x,RY(207),"—",VALUE_SIZE*nsz)
        elif key in ("solar","home"):
            value_with_unit(x,RY(207),f"{value:.2f}"," kW",VALUE_SIZE*nsz)
        else:
            value_with_unit(x,RY(207),f"{value:.0f}","%",VALUE_SIZE*nsz)
        text(x,RY(258),label,21,fill=LABEL,max_width=column_width(x))  # narrower than before, so the number leads
    charge=numeric(snapshot,"battery_charge",True)
    discharge=numeric(snapshot,"battery_discharge",True)
    if charge is None or discharge is None:
        detail="Power unavailable"
    elif charge>0.03:
        detail=f"Charging · {power_text(charge)}"
    elif discharge>0.03:
        detail=f"Discharging · {power_text(discharge)}"
    else:
        detail="Idle"
    text(bx,RY(291),detail,19,fill=LABEL,max_width=245)
    for x,(key,_,_) in zip(xs[3:],enabled):
        p=numeric(snapshot,f"{key}_power",True)
        text(x,RY(291),"—" if p is None else (f"Charging · {power_text(p)}" if p>0.05 else "Not charging"),19,fill=LABEL,max_width=column_width(x))
    weather=snapshot.get("weather") or {}
    attrs=weather.get("attributes",{})
    condition=weather.get("state","")
    temp=finite(attrs.get("temperature"))
    unit=attrs.get("temperature_unit", "")
    temp_text="—" if temp is None else f"{temp:.0f}"
    tsize=int(TEMP_SIZE*nsz)
    text(WX(1700),WY(388),temp_text,tsize)
    if temp is not None:
        # Degree sign and unit as one small raised mark, so the ring is not as heavy as the digits.
        box=td.textbbox((WX(1700),WY(388)),temp_text,font=F(tsize),anchor="mm")
        text(box[2]+4,box[1]+4,"°"+unit.lstrip("°"),24,anchor="lm")
    text(WX(1712),WY(458),WEATHER_NAMES.get(condition,"Weather unavailable"),26,max_width=340)
    text(WX(1712),WY(492),labels["location_name"],21,fill=LABEL,max_width=340)
    future=[]
    today=now.date()
    for item in forecast:
        try:
            stamp=datetime.fromisoformat(item["datetime"].replace("Z","+00:00"))
            if stamp.tzinfo is not None:
                stamp=stamp.astimezone(now.tzinfo)
            if stamp.date()>today:
                future.append((stamp,item))
        except (KeyError, ValueError, TypeError):
            continue
    future.sort(key=lambda item:item[0])
    # The next day always comes first, read from left to right, on either side.
    for i,x in enumerate(sorted(WX(x) for x in (1560,1660,1760,1860))):
        if i<len(future):
            stamp,item=future[i]
            text(x,WY(535),stamp.strftime("%a"),21)
            if not outline_weather(layer,x,WY(573),item.get("condition",""),.55,paint=im,style=st["forecast_icons"]):
                text(x,WY(573),"—",24)
            high=finite(item.get("temperature"))
            text(x,WY(622),"—" if high is None else f"{high:.0f}°",24)
        else:
            text(x,WY(575),"—",24)
    tint=im.filter(ImageFilter.GaussianBlur(28))  # before the glow, so the glow does not tint the letters
    strokes=_strokes(im,LETTER_TEXTURE) if LETTER_TEXTURE else None
    # Glow: the text shapes, widened and blurred, in warm paper colour under the text.
    alpha=layer.getchannel("A").filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(7))
    light=st["tone"]=="light"
    glow=GLOWS.get(st["glow"],GLOW_STRENGTH)
    alpha=alpha.point(lambda v:int(v*glow))
    im.paste(Image.new("RGB",im.size,SHADOW if light else GLOW),(0,0),alpha)
    # Colour from the painting: blur it, then darken by the depth of each letter
    # (light text on a dark picture: lighten it the same way instead).
    primary,secondary=TONES.get(st["tone"],TONES["normal"])
    lo,hi=_lum(INK),_lum(LABEL)
    def depth(v):
        t=min(1.0,max(0.0,(v-lo)/(hi-lo))) if hi!=lo else 0.0
        return int(255*(primary+t*(secondary-primary)))
    k=layer.convert("RGB").convert("L").point(depth)
    if light:
        painted=ImageOps.invert(ImageChops.multiply(ImageOps.invert(tint),Image.merge("RGB",(k,k,k))))
    else:
        painted=ImageChops.multiply(tint,Image.merge("RGB",(k,k,k)))
    if strokes is not None:
        # The letters get the relief of the paint under them, as if painted on the same canvas.
        painted=ImageChops.multiply(painted,Image.merge("RGB",(strokes,)*3)).point(lambda v:min(255,v*2))
    im.paste(painted,(0,0),layer.getchannel("A").point(lambda v:v*92//100))
    out=Path(output)
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=".frame_energy_",suffix=".jpg",dir=out.parent,delete=False) as f:
        tmp=Path(f.name)
    try:
        im.save(tmp,"JPEG",quality=93,subsampling=0)
        os.replace(tmp,out)
    finally:
        tmp.unlink(missing_ok=True)
