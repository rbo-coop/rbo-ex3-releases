#import <Foundation/Foundation.h>
#import <CoreText/CoreText.h>
#import <CoreGraphics/CoreGraphics.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

static int W, H;
static uint8_t *pix;

static uint8_t *at(int x, int y) { return pix + ((y * W + x) * 4); }

static int darkRed(const uint8_t *p) {
  int b = p[0], g = p[1], r = p[2], a = p[3];
  return a > 200 && r > 80 && r < 210 && g < 90 && b < 70 && r > g + 40;
}

static int nearWhite(const uint8_t *p) {
  return p[3] > 200 && p[0] > 210 && p[1] > 210 && p[2] > 210;
}

static int nearBlack(const uint8_t *p) {
  return p[3] > 200 && p[0] < 55 && p[1] < 55 && p[2] < 55;
}

static int olive(const uint8_t *p) {
  int b = p[0], g = p[1], r = p[2];
  return p[3] > 200 && g > 110 && g > r + 12 && g > b + 25 && r > 40 && b < 160;
}

static void paint(int x, int y, int b, int g, int r, int a) {
  uint8_t *d = at(x, y);
  d[0] = b; d[1] = g; d[2] = r; d[3] = a;
}

// Paint over seed ink and a fat halo, copying the nearest original pixel that
// is outside the mask. A thin mask only smears the letter's own gray edge.
static void wipe(int x0, int y0, int bw, int bh, int (*seed)(const uint8_t *), int (*keep)(const uint8_t *), int dilate) {
  int n = bw * bh;
  uint8_t *mark = calloc((size_t)n, 1);
  uint8_t *snap = malloc((size_t)W * H * 4);
  memcpy(snap, pix, (size_t)W * H * 4);
  for (int y = 0; y < bh; y++) for (int x = 0; x < bw; x++) {
    const uint8_t *p = snap + ((y0 + y) * W + x0 + x) * 4;
    if (keep && keep(p)) continue;
    if (seed(p)) mark[y * bw + x] = 1;
  }
  for (int pass = 0; pass < dilate; pass++) {
    uint8_t *grown = malloc((size_t)n);
    memcpy(grown, mark, (size_t)n);
    for (int y = 0; y < bh; y++) for (int x = 0; x < bw; x++) {
      if (!mark[y * bw + x]) continue;
      for (int dy = -1; dy <= 1; dy++) for (int dx = -1; dx <= 1; dx++) {
        int nx = x + dx, ny = y + dy;
        if (nx < 0 || ny < 0 || nx >= bw || ny >= bh || grown[ny * bw + nx]) continue;
        const uint8_t *p = snap + ((y0 + ny) * W + x0 + nx) * 4;
        if (keep && keep(p)) continue;
        grown[ny * bw + nx] = 1;
      }
    }
    memcpy(mark, grown, (size_t)n);
    free(grown);
  }
  for (int y = 0; y < bh; y++) for (int x = 0; x < bw; x++) {
    if (!mark[y * bw + x]) continue;
    int found = 0;
    for (int rad = 1; rad <= 48 && !found; rad++) {
      for (int dy = -rad; dy <= rad && !found; dy++) for (int dx = -rad; dx <= rad; dx++) {
        if (abs(dx) != rad && abs(dy) != rad) continue;
        int nx = x + dx, ny = y + dy;
        if (nx < 0 || ny < 0 || nx >= bw || ny >= bh || mark[ny * bw + nx]) continue;
        const uint8_t *s = snap + ((y0 + ny) * W + x0 + nx) * 4;
        if (s[3] < 160) continue;
        memcpy(at(x0 + x, y0 + y), s, 4);
        found = 1;
      }
    }
  }
  free(mark);
  free(snap);
}

static void drawBox(int x, int y, int w, int h, NSString *text, CGFloat r, CGFloat g, CGFloat b, int stroke) {
  CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
  uint8_t *buf = calloc((size_t)w * h, 4);
  CGContextRef ctx = CGBitmapContextCreate(buf, w, h, 8, w * 4, cs,
    kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little);
  CGContextClearRect(ctx, CGRectMake(0, 0, w, h));
  CGFloat size = h * 0.72;
  CGFloat margin = 2;
  CTFontRef font = NULL;
  CFAttributedStringRef as = NULL;
  CTFramesetterRef frames = NULL;
  for (int attempt = 0; attempt < 12; attempt++) {
    if (font) CFRelease(font);
    font = CTFontCreateWithName(CFSTR("Helvetica-Bold"), size, NULL);
    CGColorRef color = CGColorCreateGenericRGB(r, g, b, 1);
    CTTextAlignment align = kCTTextAlignmentCenter;
    CTParagraphStyleSetting set = {kCTParagraphStyleSpecifierAlignment, sizeof(align), &align};
    CTParagraphStyleRef style = CTParagraphStyleCreate(&set, 1);
    NSDictionary *attrs = @{
      (id)kCTFontAttributeName: (__bridge id)font,
      (id)kCTForegroundColorAttributeName: (__bridge id)color,
      (id)kCTParagraphStyleAttributeName: (__bridge id)style
    };
    as = CFAttributedStringCreate(NULL, (__bridge CFStringRef)text, (__bridge CFDictionaryRef)attrs);
    CFRelease(style);
    CGColorRelease(color);
    frames = CTFramesetterCreateWithAttributedString(as);
    // The constrained size is capped by the box, so it cannot tell us the line was clipped.
    CGSize fit = CTFramesetterSuggestFrameSizeWithConstraints(frames, CFRangeMake(0, 0), NULL,
      CGSizeMake(10000, h), NULL);
    if (fit.width <= w - margin * 2 && fit.height <= h) break;
    size -= 1.5;
    CFRelease(frames); CFRelease(as); frames = NULL; as = NULL;
  }
  CGMutablePathRef path = CGPathCreateMutable();
  CGPathAddRect(path, NULL, CGRectMake(margin, 1, w - margin * 2, h - 2));
  CTFrameRef frame = CTFramesetterCreateFrame(frames, CFRangeMake(0, 0), path, NULL);
  CGContextSetTextMatrix(ctx, CGAffineTransformIdentity);
  if (stroke) {
    CGContextSetTextDrawingMode(ctx, kCGTextFillStroke);
    CGContextSetStrokeColor(ctx, (CGFloat[]){stroke == 2 ? 0 : 1, stroke == 2 ? 0 : 1, stroke == 2 ? 0 : 1, 1});
    CGContextSetLineWidth(ctx, h > 40 ? 4 : 2);
  }
  CTFrameDraw(frame, ctx);
  CGContextFlush(ctx);
  for (int row = 0; row < h; row++) for (int col = 0; col < w; col++) {
    const uint8_t *s = buf + (row * w + col) * 4;
    int a = s[3];
    if (!a) continue;
    uint8_t *d = at(x + col, y + row);
    d[0] = (uint8_t)(s[0] * 255 / a);
    d[1] = (uint8_t)(s[1] * 255 / a);
    d[2] = (uint8_t)(s[2] * 255 / a);
    d[3] = (uint8_t)a;
  }
  CFRelease(frame); CFRelease(path); CFRelease(frames); CFRelease(as); CFRelease(font);
  CGContextRelease(ctx); CGColorSpaceRelease(cs); free(buf);
}

static void fill(int x, int y, int w, int h, int b, int g, int r, int a) {
  for (int row = 0; row < h; row++) for (int col = 0; col < w; col++)
    paint(x + col, y + row, b, g, r, a);
}

static void clearRect(int x, int y, int w, int h) {
  for (int row = 0; row < h; row++) {
    if (y + row < 0 || y + row >= H) continue;
    int cx = x < 0 ? 0 : x;
    int cw = (x + w > W ? W : x + w) - cx;
    if (cw > 0) memset(at(cx, y + row), 0, (size_t)cw * 4);
  }
}

static void fillRGBA(int x, int y, int w, int h, int r, int g, int b, int a) {
  for (int row = 0; row < h; row++) for (int col = 0; col < w; col++) {
    uint8_t *d = at(x + col, y + row);
    d[0] = (uint8_t)r; d[1] = (uint8_t)g; d[2] = (uint8_t)b; d[3] = (uint8_t)a;
  }
}

static void drawTextRGBA(int x, int y, int w, int h, NSString *text, CGFloat maxSize,
                         CGFloat r, CGFloat g, CGFloat b, int center,
                         CGFloat strokeWidth, CGFloat sr_c, CGFloat sg_c, CGFloat sb_c, int shadow) {
  if (text.length == 0 || w <= 2 || h <= 2) return;
  CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
  uint8_t *buf = calloc((size_t)w * h, 4);
  CGContextRef ctx = CGBitmapContextCreate(buf, w, h, 8, w * 4, cs,
    kCGImageAlphaPremultipliedLast | kCGBitmapByteOrder32Big);
  CGContextClearRect(ctx, CGRectMake(0, 0, w, h));
  CGContextSetTextMatrix(ctx, CGAffineTransformIdentity);
  CTTextAlignment align = center ? kCTTextAlignmentCenter : kCTTextAlignmentLeft;
  CTParagraphStyleSetting set = {kCTParagraphStyleSpecifierAlignment, sizeof(align), &align};
  CTParagraphStyleRef style = CTParagraphStyleCreate(&set, 1);

  CGFloat size = maxSize;
  CGFloat margin = 2.0;
  CTFontRef font = NULL;
  CFAttributedStringRef as = NULL;
  CTFramesetterRef fs = NULL;
  CGColorRef fgCol = CGColorCreateGenericRGB(r, g, b, 1.0);
  int multiline = [text containsString:@"\n"];
  for (int attempt = 0; attempt < 24; attempt++) {
    if (font) CFRelease(font);
    font = CTFontCreateWithName(CFSTR("Helvetica-Bold"), size, NULL);
    NSDictionary *attrs = @{
      (id)kCTFontAttributeName: (__bridge id)font,
      (id)kCTForegroundColorAttributeName: (__bridge id)fgCol,
      (id)kCTParagraphStyleAttributeName: (__bridge id)style
    };
    as = CFAttributedStringCreate(NULL, (__bridge CFStringRef)text, (__bridge CFDictionaryRef)attrs);
    fs = CTFramesetterCreateWithAttributedString(as);
    CGSize fit = CTFramesetterSuggestFrameSizeWithConstraints(
      fs, CFRangeMake(0, 0), NULL,
      CGSizeMake(multiline ? (w - margin * 2) : 10000.0, 10000.0), NULL);
    if (fit.width <= w - margin * 2 && fit.height <= h - 1.0) break;
    if (size <= 7.0) break;
    size -= 0.75;
    CFRelease(fs); CFRelease(as); fs = NULL; as = NULL;
  }
  CGSize fit = CTFramesetterSuggestFrameSizeWithConstraints(
    fs, CFRangeMake(0, 0), NULL,
    CGSizeMake(multiline ? (w - margin * 2) : 10000.0, 10000.0), NULL);
  CGFloat yPad = (h - fit.height) * 0.5;
  if (yPad < 0.0) yPad = 0.0;
  CGRect drawRect = CGRectMake(margin, yPad * 0.6, w - margin * 2, h - yPad * 0.6);

  if (shadow) {
    CGColorRef shCol = CGColorCreateGenericRGB(0, 0, 0, 0.90);
    NSDictionary *shAttrs = @{
      (id)kCTFontAttributeName: (__bridge id)font,
      (id)kCTForegroundColorAttributeName: (__bridge id)shCol,
      (id)kCTParagraphStyleAttributeName: (__bridge id)style
    };
    CFAttributedStringRef sAs = CFAttributedStringCreate(NULL, (__bridge CFStringRef)text, (__bridge CFDictionaryRef)shAttrs);
    CTFramesetterRef sFs = CTFramesetterCreateWithAttributedString(sAs);
    CGMutablePathRef sPath = CGPathCreateMutable();
    CGPathAddRect(sPath, NULL, drawRect);
    CTFrameRef sFrame = CTFramesetterCreateFrame(sFs, CFRangeMake(0, 0), sPath, NULL);
    CGContextSaveGState(ctx);
    CGContextTranslateCTM(ctx, 1.5, -1.5);
    CTFrameDraw(sFrame, ctx);
    CGContextRestoreGState(ctx);
    CFRelease(sFrame); CFRelease(sPath); CFRelease(sFs); CFRelease(sAs); CGColorRelease(shCol);
  }

  if (strokeWidth > 0.0) {
    // Draw outer stroke pass first so fill remains crisp and thick.
    CGColorRef stCol = CGColorCreateGenericRGB(sr_c, sg_c, sb_c, 1.0);
    NSDictionary *stAttrs = @{
      (id)kCTFontAttributeName: (__bridge id)font,
      (id)kCTForegroundColorAttributeName: (__bridge id)stCol,
      (id)kCTParagraphStyleAttributeName: (__bridge id)style
    };
    CFAttributedStringRef stAs = CFAttributedStringCreate(NULL, (__bridge CFStringRef)text, (__bridge CFDictionaryRef)stAttrs);
    CTFramesetterRef stFs = CTFramesetterCreateWithAttributedString(stAs);
    CGMutablePathRef stPath = CGPathCreateMutable();
    CGPathAddRect(stPath, NULL, drawRect);
    CTFrameRef stFrame = CTFramesetterCreateFrame(stFs, CFRangeMake(0, 0), stPath, NULL);
    CGContextSetTextDrawingMode(ctx, kCGTextStroke);
    CGContextSetStrokeColor(ctx, (CGFloat[]){sr_c, sg_c, sb_c, 1.0});
    CGContextSetLineWidth(ctx, strokeWidth);
    CGContextSetLineJoin(ctx, kCGLineJoinRound);
    CTFrameDraw(stFrame, ctx);
    CFRelease(stFrame); CFRelease(stPath); CFRelease(stFs); CFRelease(stAs); CGColorRelease(stCol);
  }

  CGMutablePathRef path = CGPathCreateMutable();
  CGPathAddRect(path, NULL, drawRect);
  CTFrameRef frame = CTFramesetterCreateFrame(fs, CFRangeMake(0, 0), path, NULL);
  CGContextSetTextDrawingMode(ctx, kCGTextFill);
  CTFrameDraw(frame, ctx);
  CGContextFlush(ctx);

  for (int row = 0; row < h; row++) for (int col = 0; col < w; col++) {
    const uint8_t *s = buf + (row * w + col) * 4;
    int sa = s[3];
    if (!sa) continue;
    uint8_t *d = at(x + col, y + row);
    int da = d[3];
    int sr = s[0] * 255 / sa;
    int sg = s[1] * 255 / sa;
    int sb = s[2] * 255 / sa;
    if (da == 0) {
      d[0] = (uint8_t)sr; d[1] = (uint8_t)sg; d[2] = (uint8_t)sb; d[3] = (uint8_t)sa;
    } else {
      d[0] = (uint8_t)((sr * sa + d[0] * (255 - sa) + 127) / 255);
      d[1] = (uint8_t)((sg * sa + d[1] * (255 - sa) + 127) / 255);
      d[2] = (uint8_t)((sb * sa + d[2] * (255 - sa) + 127) / 255);
      d[3] = (uint8_t)(sa + da * (255 - sa) / 255);
    }
  }
  CFRelease(frame); CFRelease(path); CFRelease(fs); CFRelease(as);
  CFRelease(font); CFRelease(style); CGColorRelease(fgCol);
  CGContextRelease(ctx); CGColorSpaceRelease(cs); free(buf);
}

static void translateResult(void) {
  // Loose DATA/CG/Result/RESULT.IMG is already English except for the "ランキングメニュー" pill
  // (rounded pill endcaps span y=167..205) and the save prompt at (368, 773).
  clearRect(50, 146, 350, 21);
  fillRGBA(48, 167, 348, 1, 255, 255, 255, 255);
  fillRGBA(48, 168, 348, 37, 102, 112, 255, 255);
  fillRGBA(48, 205, 348, 2, 255, 255, 255, 255);
  drawTextRGBA(64, 171, 320, 30, @"Ranking Menu", 23.0, 1.0, 1.0, 1.0, 1, 2.5, 0.08, 0.14, 0.45, 1);
  // Save prompt on empty black, after PAGE.
  clearRect(364, 770, 242, 24);
  drawTextRGBA(366, 772, 238, 19, @"Choose where to save.", 14.0, 1.0, 1.0, 1.0, 0, 1.5, 0.0, 0.0, 0.0, 0);
}

static int swordBlue(const uint8_t *p) {
  int b = p[0], g = p[1], r = p[2];
  return p[3] > 180 && b > 150 && r < 80 && g < 110 && b > r + 70;
}

static int inkExtreme(const uint8_t *p) {
  int b = p[0], g = p[1], r = p[2];
  if (p[3] < 200) return 0;
  int mx = r > g ? (r > b ? r : b) : (g > b ? g : b);
  int mn = r < g ? (r < b ? r : b) : (g < b ? g : b);
  return mx - mn < 40 && (mx > 185 || mn < 60);
}

static int darkOlive(const uint8_t *p) {
  int b = p[0], g = p[1], r = p[2];
  return p[3] > 160 && g > 40 && g < 180 && r < 110 && b < 70 && g > r + 10 && g > b + 15;
}

static void translateNobot(void) {
  // Headline. NO! BOT!! sits lower and stays; it is already English.
  wipe(0, 2, 660, 78, inkExtreme, swordBlue, 8);
  drawBox(8, 6, 300, 64, @"No way!!", 0, 0, 0, 1);
  drawBox(340, 6, 300, 64, @"Never.", 0, 0, 0, 1);
  // Left shout. The matching "No~~~!!" starts further right and stays.
  wipe(0, 200, 214, 130, darkOlive, NULL, 5);
  drawBox(2, 228, 208, 50, @"Bots are lame!!", 0.45, 0.62, 0.16, 2);
  // Footer across the characters. White letters and the black rim.
  wipe(40, 428, 580, 54, inkExtreme, NULL, 5);
  drawBox(36, 444, 580, 30, @"Using a bot is a nuisance. Never do it!!", 1, 1, 1, 2);
}

static void drawSystemLineRGBA(int x, int y, int w, int h, NSString *text, CGFloat fontSize, CGFloat r, CGFloat g, CGFloat b) {
  CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
  uint8_t *buf = calloc((size_t)w * h, 4);
  // Premultiplied RGBA in memory (byte 0 = R, 1 = G, 2 = B, 3 = A) to match SYSTEM.IMG.
  CGContextRef ctx = CGBitmapContextCreate(buf, w, h, 8, w * 4, cs,
    kCGImageAlphaPremultipliedLast | kCGBitmapByteOrder32Big);
  CGContextClearRect(ctx, CGRectMake(0, 0, w, h));
  CGContextSetTextMatrix(ctx, CGAffineTransformIdentity);
  CTTextAlignment align = kCTTextAlignmentCenter;
  CTParagraphStyleSetting set = {kCTParagraphStyleSpecifierAlignment, sizeof(align), &align};
  CTParagraphStyleRef style = CTParagraphStyleCreate(&set, 1);
  CTFontRef font = CTFontCreateWithName(CFSTR("Helvetica-Bold"), fontSize, NULL);
  // Draw crisp 2px dark drop shadow first, then outlined colored lettering.
  CGColorRef shadowCol = CGColorCreateGenericRGB(0, 0, 0, 0.92);
  NSDictionary *shadowAttrs = @{
    (id)kCTFontAttributeName: (__bridge id)font,
    (id)kCTForegroundColorAttributeName: (__bridge id)shadowCol,
    (id)kCTParagraphStyleAttributeName: (__bridge id)style
  };
  CFAttributedStringRef sAs = CFAttributedStringCreate(NULL, (__bridge CFStringRef)text, (__bridge CFDictionaryRef)shadowAttrs);
  CTFramesetterRef sFs = CTFramesetterCreateWithAttributedString(sAs);
  CGMutablePathRef sPath = CGPathCreateMutable();
  CGPathAddRect(sPath, NULL, CGRectMake(2, 0, w - 4, h - 2));
  CTFrameRef sFrame = CTFramesetterCreateFrame(sFs, CFRangeMake(0, 0), sPath, NULL);
  CGContextSaveGState(ctx);
  CGContextTranslateCTM(ctx, 2.0, -2.0);
  CTFrameDraw(sFrame, ctx);
  CGContextRestoreGState(ctx);
  CFRelease(sFrame); CFRelease(sPath); CFRelease(sFs); CFRelease(sAs); CGColorRelease(shadowCol);

  CGColorRef fgCol = CGColorCreateGenericRGB(r, g, b, 1.0);
  NSDictionary *fgAttrs = @{
    (id)kCTFontAttributeName: (__bridge id)font,
    (id)kCTForegroundColorAttributeName: (__bridge id)fgCol,
    (id)kCTParagraphStyleAttributeName: (__bridge id)style
  };
  CFAttributedStringRef as = CFAttributedStringCreate(NULL, (__bridge CFStringRef)text, (__bridge CFDictionaryRef)fgAttrs);
  CTFramesetterRef fs = CTFramesetterCreateWithAttributedString(as);
  CGMutablePathRef path = CGPathCreateMutable();
  CGPathAddRect(path, NULL, CGRectMake(2, 0, w - 4, h - 2));
  CTFrameRef frame = CTFramesetterCreateFrame(fs, CFRangeMake(0, 0), path, NULL);
  CGContextSetTextDrawingMode(ctx, kCGTextFillStroke);
  CGContextSetStrokeColor(ctx, (CGFloat[]){0.0, 0.0, 0.0, 0.85});
  CGContextSetLineWidth(ctx, 1.2);
  CTFrameDraw(frame, ctx);
  CGContextFlush(ctx);

  for (int row = 0; row < h; row++) for (int col = 0; col < w; col++) {
    const uint8_t *s = buf + (row * w + col) * 4;
    int sa = s[3];
    if (!sa) continue;
    uint8_t *d = at(x + col, y + row);
    int da = d[3];
    int sr = s[0] * 255 / sa;
    int sg = s[1] * 255 / sa;
    int sb = s[2] * 255 / sa;
    if (da == 0) {
      d[0] = (uint8_t)sr; d[1] = (uint8_t)sg; d[2] = (uint8_t)sb; d[3] = (uint8_t)sa;
    } else {
      d[0] = (uint8_t)((sr * sa + d[0] * (255 - sa) + 127) / 255);
      d[1] = (uint8_t)((sg * sa + d[1] * (255 - sa) + 127) / 255);
      d[2] = (uint8_t)((sb * sa + d[2] * (255 - sa) + 127) / 255);
      d[3] = (uint8_t)(sa + da * (255 - sa) / 255);
    }
  }
  CFRelease(frame); CFRelease(path); CFRelease(fs); CFRelease(as);
  CGColorRelease(fgCol); CFRelease(font); CFRelease(style);
  CGContextRelease(ctx); CGColorSpaceRelease(cs); free(buf);
}

static void translateSystem(void) {
  // The English patch cleared the Japanese defeat notice inside (576, 320, 360, 120)
  // without adding replacement text. Restore the two-line notice in matching colors.
  drawSystemLineRGBA(590, 348, 332, 34, @"Your adventure has failed.", 22.0, 1.00, 0.58, 0.08);
  drawSystemLineRGBA(590, 386, 332, 30, @"Press any button to continue.", 18.0, 0.68, 0.89, 0.97);
  // Bottom-right demo/preset character nicknames (x=920..1024, y=800..1024, 14 rows of 16px).
  NSArray *demo = @[
    @"Novice-M", @"Novice-F", @"Swordman-M", @"Swordman-F",
    @"Archer-M", @"Archer-F", @"Mage-M", @"Mage-F",
    @"Merchant-M", @"Merchant-F", @"Acolyte-M", @"Acolyte-F",
    @"Thief-M", @"Thief-F"
  ];
  clearRect(918, 798, 106, 226);
  for (NSUInteger i = 0; i < demo.count; i++) {
    drawTextRGBA(922, 800 + (int)i * 16, 100, 15, demo[i], 11.5, 1.0, 1.0, 1.0, 0, 2.0, 0.0, 0.0, 0.0, 0);
  }
}

static void translateStSelect(void) {
  // Loose DATA/CG/StageSelect/ST_SELECT.IMG already has italicized English stage names.
  // Translate the two orange subtitles, the Arena battle prefix/suffix ("第"/"戦"), and the 3 banners.
  clearRect(6, 33, 285, 25);
  drawTextRGBA(8, 34, 280, 22, @"Choose your destination", 15.0, 1.00, 0.68, 0.16, 0, 2.4, 0.0, 0.0, 0.0, 1);
  clearRect(6, 224, 275, 26);
  drawTextRGBA(8, 226, 270, 22, @"Choose a stage to challenge", 15.0, 1.00, 0.68, 0.16, 0, 2.4, 0.0, 0.0, 0.0, 1);
  // Arena battle number prefix/suffix ("第" -> "#", "戦" -> "").
  clearRect(654, 444, 56, 50);
  drawTextRGBA(658, 446, 48, 46, @"#", 36.0, 1.0, 1.0, 1.0, 1, 4.0, 0.0, 0.0, 0.0, 1);
  clearRect(654, 974, 56, 50);
  // Right-side placeholder banners ("ピラ", "スフィ", "アマツ") on white background.
  NSArray *cards = @[@"Pyramid", @"Sphinx", @"Amatsu"];
  for (NSUInteger i = 0; i < cards.count; i++) {
    int y = 720 + (int)i * 48;
    fillRGBA(752, y, 228, 41, 255, 255, 255, 255);
    drawTextRGBA(758, y + 4, 216, 33, cards[i], 22.0, 0.12, 0.22, 0.48, 0, 0.0, 0, 0, 0, 0);
  }
}

static void translateRanking(void) {
  // 10 Japanese playtime rank badges at x=118..208, y=84 + 48*i, h=44.
  NSArray *ranks = @[
    @"Outcast", @"Fanatic", @"Ultra", @"Addict", @"Demon",
    @"Duke", @"Marquis", @"Earl", @"Viscount", @"Baron"
  ];
  for (NSUInteger i = 0; i < ranks.count; i++) {
    int y = 84 + (int)i * 48;
    clearRect(116, y, 92, 44);
    drawTextRGBA(116, y + 6, 92, 32, ranks[i], 20.0, 1.0, 1.0, 1.0, 1, 3.2, 0.0, 0.0, 0.0, 1);
  }
}

static void translateStageCaution(int ex2) {
  clearRect(0, 0, W, H);
  if (!ex2) {
    NSArray *top = @[
      @"Watch out for enemies in the sand!",
      @"Scorpion's weak point is its tail!",
      @"Defeat all enemies in the area!",
      @"Clear out the trained Porings!",
      @"Danger! Crouch to dodge!"
    ];
    for (NSUInteger i = 0; i < top.count; i++) {
      drawTextRGBA(16, (int)i * 64 + 10, 480, 46, top[i], 24.0, 1.0, 0.88, 0.82, 1, 4.0, 0.72, 0.06, 0.04, 1);
    }
    drawTextRGBA(4, 392, 188, 46, @"Aim for the talisman!", 19.0, 1.0, 0.88, 0.82, 1, 3.5, 0.72, 0.06, 0.04, 1);
    drawTextRGBA(196, 392, 120, 46, @"Run away!", 21.0, 1.0, 0.88, 0.82, 1, 3.5, 0.72, 0.06, 0.04, 1);
    drawTextRGBA(324, 392, 184, 46, @"Aim for the head!", 20.0, 1.0, 0.88, 0.82, 1, 3.5, 0.72, 0.06, 0.04, 1);
    drawTextRGBA(6, 456, 248, 46, @"Hit the glowing feeler!", 20.0, 1.0, 0.88, 0.82, 1, 3.5, 0.72, 0.06, 0.04, 1);
    drawTextRGBA(260, 456, 246, 46, @"Sprint straight through!", 20.0, 1.0, 0.88, 0.82, 1, 3.5, 0.72, 0.06, 0.04, 1);
  } else {
    drawTextRGBA(16, 10, 480, 46, @"Track its position on radar!", 24.0, 1.0, 0.88, 0.82, 1, 4.0, 0.72, 0.06, 0.04, 1);
    drawTextRGBA(16, 76, 480, 46, @"Guard to create an opening!", 24.0, 1.0, 0.88, 0.82, 1, 4.0, 0.72, 0.06, 0.04, 1);
  }
}

static void translateSkillNames(int sheet) {
  clearRect(0, 0, W, H);
  NSArray *left = nil, *right = nil;
  if (sheet == 1) {
    left = @[
      @"First Aid", @"Play Dead", @"", @"Moving HP Recovery", @"Fatal Blow",
      @"Auto Berserk", @"Sword Mastery", @"Two-Handed Mastery", @"Increase HP Recovery",
      @"Bash", @"Magnum Break", @"Provoke", @"Endure"
    ];
    right = @[
      @"Arrow Crafting", @"Charge Arrow", @"Owl's Eye", @"Vulture's Eye",
      @"Double Strafing", @"Arrow Shower", @"Attention Concentrate"
    ];
  } else if (sheet == 2) {
    left = @[
      @"Energy Coat", @"Increase SP Recovery", @"Napalm Beat", @"Soul Strike",
      @"Safety Wall", @"Stone Curse", @"Sight", @"Fire Bolt", @"Fire Ball",
      @"Fire Wall", @"Cold Bolt", @"Frost Diver", @"Lightning Bolt", @"Thunderstorm"
    ];
    right = @[
      @"Cart Revolution", @"Change Cart", @"Crazy Uproar", @"Enlarge Weight Limit",
      @"Discount", @"Overcharge", @"Pushcart", @"Item Appraisal", @"Vending", @"Mammonite"
    ];
  } else {
    left = @[
      @"Sprinkle Sand", @"Back Slide", @"Find Stone", @"Throw Stone",
      @"Double Attack", @"Improve Dodge", @"Steal", @"Hiding", @"Envenom", @"Detoxify"
    ];
    right = @[
      @"Holy Light", @"Divine Protection", @"Demon Bane", @"Heal", @"Cure",
      @"Increase Agility", @"Decrease Agility", @"Signum Crucis", @"Angelus",
      @"Blessing", @"Pneuma", @"Aqua Benedicta", @"Ruwach", @"Teleport", @"Warp Portal"
    ];
  }
  for (NSUInteger i = 0; i < left.count; i++) {
    if ([left[i] length])
      drawTextRGBA(6, (int)i * 32 + 5, 244, 22, left[i], 15.0, 1.0, 1.0, 1.0, 0, 2.8, 0.0, 0.0, 0.0, 0);
  }
  for (NSUInteger i = 0; i < right.count; i++) {
    if ([right[i] length])
      drawTextRGBA(262, (int)i * 32 + 5, 244, 22, right[i], 15.0, 1.0, 1.0, 1.0, 0, 2.8, 0.0, 0.0, 0.0, 0);
  }
}

static void translateArenaEnd(int part) {
  if (part == 1) {
    // Black background on left side holds handwritten Japanese thank-you; clear without touching doodle.
    fillRGBA(0, 0, 198, 480, 0, 0, 0, 255);
    fillRGBA(198, 250, 96, 230, 0, 0, 0, 255);
    drawTextRGBA(10, 26, 184, 260, @"Thank you\nfor playing\nRBO this far!!", 24.0, 1.0, 1.0, 1.0, 0, 0.0, 0, 0, 0, 0);
    drawTextRGBA(10, 340, 270, 120, @"We'll work hard so you\nenjoy the next one too!!\n  - Namikai", 17.0, 1.0, 1.0, 1.0, 0, 0.0, 0, 0, 0, 0);
  } else {
    // Dialog box interior (x=34..300, y=200..274) and bottom footer (x=210..638, y=395..478).
    fillRGBA(34, 200, 266, 74, 0, 0, 0, 255);
    drawTextRGBA(44, 212, 246, 48, @"Impressive!", 28.0, 1.0, 1.0, 1.0, 0, 0.0, 0, 0, 0, 0);
    fillRGBA(210, 395, 428, 84, 0, 0, 0, 255);
    drawTextRGBA(340, 424, 290, 42, @"Narita's Challenge - FIN", 21.0, 1.0, 1.0, 1.0, 1, 0.0, 0, 0, 0, 0);
  }
}

int main(int argc, char **argv) {
  @autoreleasepool {
    if (argc != 3) return 1;
    NSData *in = [NSData dataWithContentsOfFile:@(argv[1])];
    const uint8_t *src = in.bytes;
    W = CFSwapInt32LittleToHost(*(uint32_t *)(src + 12));
    H = CFSwapInt32LittleToHost(*(uint32_t *)(src + 16));
    pix = calloc((size_t)W * H, 4);
    memcpy(pix, src + 20, (size_t)W * H * 4);
    NSString *file = [[@(argv[1]) lastPathComponent] uppercaseString];
    if ([file hasPrefix:@"RESULT"]) translateResult();
    else if ([file hasPrefix:@"NOBOT"]) translateNobot();
    else if ([file hasPrefix:@"SYSTEM"]) translateSystem();
    else if ([file hasPrefix:@"ST_SELECT"]) translateStSelect();
    else if ([file hasPrefix:@"RANKING"]) translateRanking();
    else if ([file hasPrefix:@"STAGE_CAUTION_EX2"]) translateStageCaution(1);
    else if ([file hasPrefix:@"STAGE_CAUTION"]) translateStageCaution(0);
    else if ([file hasPrefix:@"SKILL_NAME01"]) translateSkillNames(1);
    else if ([file hasPrefix:@"SKILL_NAME02"]) translateSkillNames(2);
    else if ([file hasPrefix:@"SKILL_NAME03"]) translateSkillNames(3);
    else if ([file hasPrefix:@"AR_ALL_CHR_CLEAR1"]) translateArenaEnd(1);
    else if ([file hasPrefix:@"AR_ALL_CHR_CLEAR2"]) translateArenaEnd(2);
    else return 2;
    NSData *out = [NSData dataWithBytes:pix length:(NSUInteger)W * H * 4];
    [out writeToFile:@(argv[2]) atomically:YES];
    printf("wrote %s %dx%d\n", argv[2], W, H);
    free(pix);
  }
  return 0;
}
