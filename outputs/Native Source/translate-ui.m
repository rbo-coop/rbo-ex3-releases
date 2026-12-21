#import <Foundation/Foundation.h>
#import <CoreText/CoreText.h>
#import <CoreGraphics/CoreGraphics.h>
#include <stdint.h>
#include <string.h>

static int W, H;
static uint8_t *pix;

static int luminance(int x, int y, int w, int h, int *ink) {
  long sum = 0; int n = 0;
  for (int row = 0; row < h; row++) for (int col = 0; col < w; col++) {
    uint8_t *p = pix + ((y + row) * W + (x + col)) * 4;
    if (p[3] < 20) continue;
    sum += p[0] + p[1] + p[2]; n++;
  }
  *ink = n;
  return n ? (int)(sum / n / 3) : 255;
}

static void clearRect(int x, int y, int w, int h) {
  for (int row = 0; row < h; row++)
    memset(pix + ((y + row) * W + x) * 4, 0, (size_t)w * 4);
}

static void blitStraight(int x, int y, int w, int h, const uint8_t *src, int white) {
  for (int row = 0; row < h; row++) for (int col = 0; col < w; col++) {
    const uint8_t *s = src + (row * w + col) * 4;
    int a = s[3];
    if (!a) continue;
    // CoreGraphics stored premultiplied BGRA. Recover straight coverage.
    int coverage = a;
    uint8_t *d = pix + ((y + row) * W + (x + col)) * 4;
    d[0] = white ? 255 : 0;
    d[1] = white ? 255 : 0;
    d[2] = white ? 255 : 0;
    d[3] = coverage;
  }
}

static void drawText(int x, int y, int w, int h, NSString *text, int white) {
  if (text.length == 0) return;
  CGColorSpaceRef cs = CGColorSpaceCreateDeviceRGB();
  uint8_t *buf = calloc((size_t)w * h, 4);
  CGContextRef ctx = CGBitmapContextCreate(buf, w, h, 8, w * 4, cs,
    kCGImageAlphaPremultipliedFirst | kCGBitmapByteOrder32Little);
  CGContextClearRect(ctx, CGRectMake(0, 0, w, h));
  CGFloat size = h >= 64 ? 22 : h >= 40 ? 16 : 15;
  CGFloat margin = 4;
  CTFontRef font = NULL;
  CFAttributedStringRef as = NULL;
  CTFramesetterRef frames = NULL;
  CGPathRef path = NULL;
  CTFrameRef frame = NULL;
  for (int attempt = 0; attempt < 8; attempt++) {
    if (font) CFRelease(font);
    font = CTFontCreateWithName(CFSTR("Helvetica"), size, NULL);
    CGColorRef color = CGColorCreateGenericRGB(white ? 1 : 0, white ? 1 : 0, white ? 1 : 0, 1);
    NSDictionary *attrs = @{
      (id)kCTFontAttributeName: (__bridge id)font,
      (id)kCTForegroundColorAttributeName: (__bridge id)color
    };
    as = CFAttributedStringCreate(NULL, (__bridge CFStringRef)text, (__bridge CFDictionaryRef)attrs);
    CGColorRelease(color);
    frames = CTFramesetterCreateWithAttributedString(as);
    CGSize fit = CTFramesetterSuggestFrameSizeWithConstraints(frames, CFRangeMake(0, 0), NULL,
      CGSizeMake(w - margin * 2, h), NULL);
    if (fit.width <= w - margin * 2 + 1 && fit.height <= h - 2) break;
    size -= 1.5;
    CFRelease(frames); CFRelease(as); frames = NULL; as = NULL;
  }
  CGMutablePathRef mutable = CGPathCreateMutable();
  CGPathAddRect(mutable, NULL, CGRectMake(margin, 1, w - margin * 2, h - 2));
  path = mutable;
  frame = CTFramesetterCreateFrame(frames, CFRangeMake(0, 0), path, NULL);
  CGContextSetTextMatrix(ctx, CGAffineTransformIdentity);
  if (white && h >= 32) {
    CGContextSetTextDrawingMode(ctx, kCGTextFillStroke);
    CGContextSetStrokeColor(ctx, (CGFloat[]){0, 0, 0, 1});
    CGContextSetLineWidth(ctx, 3);
  }
  CTFrameDraw(frame, ctx);
  CGContextFlush(ctx);
  blitStraight(x, y, w, h, buf, white);
  CFRelease(frame); CFRelease(path); CFRelease(frames); CFRelease(as); CFRelease(font);
  CGContextRelease(ctx); CGColorSpaceRelease(cs); free(buf);
}

static void putColor(int x, int y, int w, int h, NSString *text, int forceWhite) {
  int ink = 0;
  int lum = luminance(x, y, w, h, &ink);
  clearRect(x, y, w, h);
  if (ink < 30 || text.length == 0) return;
  // The system box is black, so its lines have to be light. Menu labels sit
  // on a white panel and stay dark.
  drawText(x, y, w, h, text, forceWhite || lum >= 128);
}

static void put(int x, int y, int w, int h, NSString *text) {
  putColor(x, y, w, h, text, 0);
}

static void wipe(int x, int y, int w, int h) { clearRect(x, y, w, h); }

static void lobbyLabels(void) {
  // The three lobby choices and the later commands.
  NSArray *menu = @[@"Deploy", @"Check Status", @"Quit Game", @"Reassign Stats", @"Save Character", @"Quick Save", @"Quick Load"];
  // The cursor and label share an origin. The selector is 20 pixels high
  // at native resolution and the row pitch is 18, despite the 32px cells.
  for (NSUInteger i = 0; i < menu.count; i++) {
    int y = 320 + (int)i * 32;
    clearRect(112, y, 176, 32);
    drawText(126, y + 5, 162, 27, menu[i], 0);
  }
  clearRect(112, 704, 96, 32);
  drawText(140, 708, 68, 28, @"Control:", 0);
}

static void translateLobby(void) {
  // Intro lines on the left of the sheet.
  put(0, 0, 496, 80, @"Welcome. How many of you?\n(Press a pad button to join.)");
  put(0, 80, 496, 80, @"(Release the button when you are ready.)\nOnly up to 3 players can play.\n(The game starts with 3 players.)");
  put(0, 160, 496, 80, @"You connected that many pads. I'll give you that.\nBut this game allows only 3 players.");
  put(0, 240, 496, 80, @"You connected that many pads. I'll give you that.\nBut this game allows only 3 players.");

  // The line under the menu, split around the player number.
  put(208, 704, 96, 32, @"");

  // How many players joined.
  NSArray *counts = @[@"One...", @"Two...", @"Three...", @"Four...", @"Five...", @"Six...", @"Seven...", @"Eight...", @"Nine...", @"A crowd...", @"Right."];
  for (NSUInteger i = 0; i < counts.count; i++)
    put(0, 320 + (int)i * 48, 112, 48, counts[i]);

  lobbyLabels();

  // Taunts and the question above the help line. These sit in the black box.
  putColor(496, 0, 496, 80, @"Ha ha. They really did a number on you.\nDon't let it get you down. Try again.", 1);
  putColor(496, 80, 496, 80, @"Whoa, you're dead. Far too weak. Come on.", 1);
  putColor(496, 160, 496, 32, @"Well then, what will you do?", 1);

  // One line in the system box for each command.
  putColor(496, 192, 496, 32, @"Proceed to the map selection screen.", 1);
  putColor(496, 224, 496, 32, @"You can review and assign your status.", 1);
  putColor(496, 256, 496, 32, @"Quit and return to the title screen.", 1);
  putColor(496, 288, 496, 32, @"Reset your status and skills, then assign them again.", 1);
  putColor(496, 320, 496, 32, @"Save the current character.", 1);
  putColor(496, 352, 496, 32, @"Save the whole party as temporary data.", 1);
  putColor(496, 384, 496, 32, @"Load the party's temporary data.", 1);
  putColor(496, 416, 496, 48, @"Heading out? Come back alive.", 1);
  putColor(496, 464, 496, 80, @"Quit and return to the title. Are you sure?\nConfirm: really leave     Cancel: never mind", 1);
  putColor(496, 544, 496, 80, @"Reassign status and skills. Are you sure?\nConfirm: do it     Cancel: stop", 1);
  putColor(496, 624, 496, 48, @"Saved every character's data.", 1);
  putColor(496, 672, 496, 48, @"Saved the party as a temporary file.", 1);
  putColor(496, 720, 496, 80, @"Load the party's temporary file.\nConfirm: go ahead     Cancel: wait", 1);
  putColor(496, 800, 496, 80, @"You made it back. I knew you would.\nRest up for today.", 1);
}

static void translateTitle(void) {
  // Japanese subtitle over the English logo.
  wipe(320, 28, 210, 32);
  // Japanese half of each menu label. The English half stays.
  wipe(40, 184, 56, 19);
  wipe(46, 215, 71, 18);
  wipe(45, 247, 87, 18);
  put(4, 276, 200, 22, @"Really quit?");
  wipe(12, 311, 62, 18);
  wipe(120, 311, 40, 18);
  wipe(32, 345, 62, 17);
  wipe(15, 375, 100, 18);
  wipe(214, 183, 90, 22);
  wipe(393, 183, 270, 22);
  wipe(22, 455, 95, 18);
  wipe(229, 455, 93, 18);
  wipe(39, 488, 94, 17);
  wipe(226, 488, 110, 17);
  wipe(9, 519, 128, 18);
  wipe(9, 551, 128, 18);
  wipe(9, 583, 128, 18);
  wipe(50, 616, 82, 16);
  wipe(35, 648, 93, 16);
  put(8, 676, 200, 22, @"Item Shop");
  // Help lines that have no English twin.
  put(8, 724, 460, 22, @"Sets the game difficulty.");
  put(8, 756, 460, 22, @"Adjusts the volume.");
  put(6, 790, 520, 54, @"Skips drawing to keep the speed up.\nA slow machine may make the game unplayable.\n(Does not apply to network lag.)");
  put(6, 854, 520, 38, @"Changes how background characters move.\n(If the game is slow, set this to OFF.)");
  put(6, 902, 520, 38, @"Stops the extra background scrolling.\n(If the game is slow, set this to OFF.)");
  put(4, 950, 520, 70, @"Chooses how a group plays.\nOne machine: StandAlone.\nSeveral machines on a LAN: LocalNetWork.");
}

static void translateCreate(void) {
  // The joining banner. "Push Button!" sits just below this.
  put(4, 4, 300, 60, @"Now accepting");
  // Each prompt is Japanese with a smaller English line under it. Replace both.
  put(450, 210, 380, 44, @"Select Load Data");
  put(450, 258, 380, 50, @"Input Character Name");
  put(450, 306, 380, 44, @"Select Your Class");
  put(450, 354, 380, 40, @"Assign your status.");
  put(450, 394, 380, 52, @"Select a skill.");
  put(450, 450, 380, 40, @"Select 3 cards.");
  put(450, 498, 380, 42, @"Ready?");
  put(450, 546, 380, 46, @"Yes          No          Wait...");
  put(450, 594, 380, 44, @"Save this character?");
  put(450, 642, 380, 46, @"Select a character slot.");
  put(450, 690, 380, 50, @"This overwrites the character.\n(The one in this slot is deleted.)");
  put(450, 738, 380, 28, @"Press the button to create.");
  put(450, 772, 380, 30, @"Deleting the character...");
  put(450, 818, 380, 24, @"Press the button to cancel.");
  put(450, 852, 380, 38, @"That name is already used.\n(This name can't be used.)");
  // Japanese class name. The English name begins at the next gap.
  int cls[][4] = {
    {808, 160, 80, 28}, {806, 192, 85, 28}, {807, 224, 103, 28}, {808, 256, 60, 28},
    {807, 288, 122, 28}, {806, 320, 100, 28}, {806, 352, 83, 28}, {806, 384, 64, 28},
    {807, 416, 82, 28}, {808, 448, 102, 28}, {807, 480, 103, 28}, {808, 512, 63, 28},
    {808, 544, 120, 28}, {0, 0, 0, 0}, {806, 608, 124, 28}, {806, 640, 102, 28},
    {808, 672, 104, 28}, {808, 704, 62, 28}, {806, 736, 64, 28}, {806, 768, 84, 28},
    {806, 800, 66, 28}
  };
  // Blacksmith's Japanese runs into the English, so the whole name is redrawn.
  put(800, 574, 220, 30, @"Blacksmith");
  for (int i = 0; i < 21; i++) if (cls[i][2]) wipe(cls[i][0], cls[i][1], cls[i][2], cls[i][3]);
}

int main(int argc, char **argv) {
  @autoreleasepool {
    if (argc != 3) return 1;
    NSData *in = [NSData dataWithContentsOfFile:@(argv[1])];
    if ([@(argv[1]) hasSuffix:@"LOBBY.EN.bgra"]) {
      W = H = 1024;
      if (in.length != W * H * 4) return 2;
      NSMutableData *sheet = [in mutableCopy];
      pix = sheet.mutableBytes;
      lobbyLabels();
      return [sheet writeToFile:@(argv[2]) atomically:YES] ? 0 : 3;
    }
    const uint8_t *src = in.bytes;
    W = CFSwapInt32LittleToHost(*(uint32_t *)(src + 12));
    H = CFSwapInt32LittleToHost(*(uint32_t *)(src + 16));
    pix = calloc((size_t)W * H, 4);
    memcpy(pix, src + 20, (size_t)W * H * 4);

    NSString *file = [@(argv[1]) lastPathComponent];
    if ([file hasPrefix:@"TITLE"]) translateTitle();
    else if ([file hasPrefix:@"C_CREATE"]) translateCreate();
    else translateLobby();

    NSData *out = [NSData dataWithBytes:pix length:(NSUInteger)W * H * 4];
    [out writeToFile:@(argv[2]) atomically:YES];
    printf("wrote %s %dx%d\n", argv[2], W, H);
    free(pix);
  }
  return 0;
}
