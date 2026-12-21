#import <Cocoa/Cocoa.h>
#import <QuartzCore/QuartzCore.h>
#import <pthread.h>
#import <string.h>

// Lightweight native chat overlay for the online host Mac (never affects offline or video capture).
static pthread_mutex_t chatLock = PTHREAD_MUTEX_INITIALIZER;
static NSMutableArray<NSString *> *chatLines;
static NSMutableArray<NSString *> *chatOutbox;
static unsigned chatVersion, chatRenderedVersion;
static double chatLastActive;
static BOOL chatOpen, chatInputDirty;
static NSMutableString *chatDraft;
static CATextLayer *chatLogLayer, *chatInputLayer, *partyStatusLayer, *toastLayer, *inviteCardLayer;
static NSString *partyStatusText, *toastText;
static BOOL partyStatusDirty, toastDirty;
static double toastUntil;

void setPartyStatus(const char *utf8) {
    @autoreleasepool {
        NSString *s = (utf8 && utf8[0]) ? [NSString stringWithUTF8String:utf8] : @"";
        pthread_mutex_lock(&chatLock);
        partyStatusText = s ?: @"";
        partyStatusDirty = YES;
        pthread_mutex_unlock(&chatLock);
    }
}

void showToast(const char *utf8) {
    if (!utf8 || !utf8[0]) return;
    @autoreleasepool {
        NSString *s = [NSString stringWithUTF8String:utf8];
        if (!s.length) return;
        pthread_mutex_lock(&chatLock);
        toastText = s;
        toastUntil = CACurrentMediaTime() + 2.8;
        toastDirty = YES;
        pthread_mutex_unlock(&chatLock);
    }
}

static void chatEnsureInit(void) {
    if (!chatLines) chatLines = [NSMutableArray new];
    if (!chatOutbox) chatOutbox = [NSMutableArray new];
    if (!chatDraft) chatDraft = [NSMutableString new];
}

void pushChat(const char *utf8) {
    if (!utf8 || !utf8[0]) return;
    @autoreleasepool {
        NSString *line = [NSString stringWithUTF8String:utf8];
        if (!line.length) return;
        pthread_mutex_lock(&chatLock);
        chatEnsureInit();
        [chatLines addObject:line];
        while (chatLines.count > 8) [chatLines removeObjectAtIndex:0];
        chatVersion++;
        chatLastActive = CACurrentMediaTime();
        pthread_mutex_unlock(&chatLock);
    }
}

int popChat(char *out, int cap) {
    if (!out || cap <= 1) return 0;
    @autoreleasepool {
        NSString *msg = nil;
        pthread_mutex_lock(&chatLock);
        if (chatOutbox.count) {
            msg = chatOutbox[0];
            [chatOutbox removeObjectAtIndex:0];
        }
        pthread_mutex_unlock(&chatLock);
        if (!msg) return 0;
        const char *s = msg.UTF8String;
        if (!s) return 0;
        int n = (int)strnlen(s, (size_t)(cap - 1));
        memcpy(out, s, (size_t)n);
        out[n] = '\0';
        return n;
    }
}

static BOOL handleChatKey(NSEvent *e, int *keysPtr, BOOL *donePtr, int isNaming) {
    NSEventModifierFlags mods = e.modifierFlags & NSEventModifierFlagDeviceIndependentFlagsMask;
    if (!chatOpen && inviteOverlayVisible && e.type == NSEventTypeKeyDown && !e.isARepeat && e.keyCode == 53) {
        inviteOverlayVisible = NO;
        inviteOverlayDirty = YES;
        return YES;
    }
    if (!chatOpen) {
        if (e.type == NSEventTypeKeyDown && !e.isARepeat && !isNaming && e.keyCode == 17 &&
            !(mods & (NSEventModifierFlagCommand | NSEventModifierFlagControl | NSEventModifierFlagOption))) {
            chatEnsureInit();
            [chatDraft setString:@""];
            chatOpen = YES;
            chatInputDirty = YES;
            pthread_mutex_lock(&chatLock);
            chatLastActive = CACurrentMediaTime();
            pthread_mutex_unlock(&chatLock);
            *keysPtr = 0;
            return YES;
        }
        return NO;
    }
    if (e.type == NSEventTypeKeyUp) return YES;
    if (e.keyCode == 12 && (mods & NSEventModifierFlagCommand)) {
        *donePtr = YES;
        return YES;
    }
    if (e.keyCode == 53) { // Escape cancels
        [chatDraft setString:@""];
        chatOpen = NO;
        chatInputDirty = YES;
        return YES;
    }
    if (e.keyCode == 36 || e.keyCode == 76) { // Return sends
        NSString *trimmed = [chatDraft stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        if (trimmed.length) {
            pthread_mutex_lock(&chatLock);
            chatEnsureInit();
            [chatOutbox addObject:[trimmed copy]];
            pthread_mutex_unlock(&chatLock);
        }
        [chatDraft setString:@""];
        chatOpen = NO;
        chatInputDirty = YES;
        return YES;
    }
    if (e.keyCode == 51) { // Backspace
        if (chatDraft.length) {
            [chatDraft deleteCharactersInRange:NSMakeRange(chatDraft.length - 1, 1)];
            chatInputDirty = YES;
        }
        return YES;
    }
    if (!(mods & (NSEventModifierFlagCommand | NSEventModifierFlagControl))) {
        NSString *chars = e.characters;
        if (chars.length && chatDraft.length < 160) {
            unichar ch = [chars characterAtIndex:0];
            if (ch >= 32 && ch != 127) {
                [chatDraft appendString:chars];
                if (chatDraft.length > 160) [chatDraft deleteCharactersInRange:NSMakeRange(160, chatDraft.length - 160)];
                chatInputDirty = YES;
            }
        }
    }
    return YES;
}

static NSAttributedString *formatChatLines(NSArray<NSString *> *lines) {
    NSMutableAttributedString *out = [NSMutableAttributedString new];
    NSFont *font = [NSFont systemFontOfSize:12.5 weight:NSFontWeightMedium];
    NSFont *bold = [NSFont systemFontOfSize:12.5 weight:NSFontWeightBold];
    NSColor *bodyColor = [NSColor colorWithRed:0.98 green:0.91 blue:0.80 alpha:1.0];
    NSShadow *shadow = [NSShadow new];
    shadow.shadowColor = NSColor.blackColor;
    shadow.shadowOffset = NSMakeSize(0, -1);
    shadow.shadowBlurRadius = 1.5;
    for (NSUInteger i = 0; i < lines.count; i++) {
        NSString *line = lines[i];
        if (i) [out appendAttributedString:[[NSAttributedString alloc] initWithString:@"\n"]];
        NSRange colon = [line rangeOfString:@": "];
        if (colon.location != NSNotFound && colon.location < 24) {
            NSString *prefix = [line substringToIndex:colon.location + 2];
            NSString *body = [line substringFromIndex:colon.location + 2];
            NSColor *c = [line hasPrefix:@"P2 "] ? [NSColor colorWithRed:0.60 green:0.88 blue:0.78 alpha:1.0]
                       : [line hasPrefix:@"P3 "] ? [NSColor colorWithRed:0.65 green:0.83 blue:1.00 alpha:1.0]
                                                 : [NSColor colorWithRed:1.00 green:0.82 blue:0.52 alpha:1.0];
            [out appendAttributedString:[[NSAttributedString alloc] initWithString:prefix attributes:@{
                NSFontAttributeName: bold, NSForegroundColorAttributeName: c, NSShadowAttributeName: shadow}]];
            [out appendAttributedString:[[NSAttributedString alloc] initWithString:body attributes:@{
                NSFontAttributeName: font, NSForegroundColorAttributeName: bodyColor, NSShadowAttributeName: shadow}]];
        } else {
            [out appendAttributedString:[[NSAttributedString alloc] initWithString:line attributes:@{
                NSFontAttributeName: font, NSForegroundColorAttributeName: bodyColor, NSShadowAttributeName: shadow}]];
        }
    }
    return out;
}

static void updateChatOverlay(CALayer *parent, CGFloat scale) {
    if (!parent) return;
    if (!scale) scale = 2.0;
    // Update top-left party status pill and bottom-center toast when active.
    NSString *pText = nil, *tText = nil;
    BOOL pDirty = NO, tDirty = NO;
    double tUntil = 0;
    pthread_mutex_lock(&chatLock);
    if (partyStatusDirty) { pText = partyStatusText; partyStatusDirty = NO; pDirty = YES; }
    if (toastDirty) { tText = toastText; toastDirty = NO; tDirty = YES; }
    tUntil = toastUntil;
    pthread_mutex_unlock(&chatLock);

    if ((pDirty || partyStatusLayer) && parent) {
        if (!partyStatusLayer && pText.length) {
            partyStatusLayer = [CATextLayer layer];
            partyStatusLayer.font = (__bridge CFTypeRef)@"HelveticaNeue-Medium";
            partyStatusLayer.fontSize = 12.0;
            partyStatusLayer.foregroundColor = [NSColor colorWithRed:1.0 green:0.88 blue:0.65 alpha:0.96].CGColor;
            partyStatusLayer.backgroundColor = [NSColor colorWithRed:0.08 green:0.06 blue:0.07 alpha:0.68].CGColor;
            partyStatusLayer.borderColor = [NSColor colorWithRed:0.67 green:0.50 blue:0.26 alpha:0.65].CGColor;
            partyStatusLayer.borderWidth = 1.0;
            partyStatusLayer.cornerRadius = 6.0;
            partyStatusLayer.alignmentMode = kCAAlignmentCenter;
            partyStatusLayer.contentsScale = scale;
            [parent addSublayer:partyStatusLayer];
        }
        if (partyStatusLayer && pDirty) {
            [CATransaction begin]; [CATransaction setDisableActions:YES];
            partyStatusLayer.contentsScale = scale;
            if (!pText.length) {
                partyStatusLayer.hidden = YES;
            } else {
                partyStatusLayer.hidden = NO;
                NSString *padded = [NSString stringWithFormat:@"  %@  ", pText];
                partyStatusLayer.string = padded;
                CGFloat w = fmin(parent.bounds.size.width - 104.0, fmax(120.0, padded.length * 6.8 + 16.0));
                partyStatusLayer.frame = NSMakeRect(84, parent.bounds.size.height - 27, w, 21);
            }
            [CATransaction commit];
        }
    }
    if (tDirty || toastLayer) {
        double now = CACurrentMediaTime();
        if (!toastLayer && tText.length) {
            toastLayer = [CATextLayer layer];
            toastLayer.font = (__bridge CFTypeRef)@"HelveticaNeue-Bold";
            toastLayer.fontSize = 13.0;
            toastLayer.foregroundColor = [NSColor colorWithRed:0.13 green:0.10 blue:0.06 alpha:1.0].CGColor;
            toastLayer.backgroundColor = [NSColor colorWithRed:1.0 green:0.82 blue:0.52 alpha:0.94].CGColor;
            toastLayer.cornerRadius = 7.0;
            toastLayer.alignmentMode = kCAAlignmentCenter;
            toastLayer.contentsScale = scale;
            [parent addSublayer:toastLayer];
        }
        if (toastLayer) {
            BOOL show = now < tUntil;
            if (tDirty || toastLayer.hidden == show) {
                [CATransaction begin]; [CATransaction setDisableActions:YES];
                toastLayer.contentsScale = scale;
                toastLayer.hidden = !show;
                if (tDirty && tText.length) {
                    toastLayer.string = tText;
                    CGFloat w = fmin(parent.bounds.size.width - 40.0, fmax(220.0, tText.length * 7.4 + 28.0));
                    toastLayer.frame = NSMakeRect((parent.bounds.size.width - w) * 0.5, 52, w, 24);
                }
                [CATransaction commit];
            }
        }
    }
    if (inviteOverlayDirty || inviteCardLayer) {
        if (!inviteCardLayer && inviteOverlayVisible && inviteOverlayText.length) {
            inviteCardLayer = [CATextLayer layer];
            inviteCardLayer.wrapped = YES;
            inviteCardLayer.font = (__bridge CFTypeRef)@"Menlo-Bold";
            inviteCardLayer.fontSize = 13.0;
            inviteCardLayer.foregroundColor = [NSColor colorWithRed:1.0 green:0.90 blue:0.70 alpha:1.0].CGColor;
            inviteCardLayer.backgroundColor = [NSColor colorWithRed:0.11 green:0.07 blue:0.08 alpha:0.93].CGColor;
            inviteCardLayer.borderColor = [NSColor colorWithRed:1.0 green:0.82 blue:0.52 alpha:0.9].CGColor;
            inviteCardLayer.borderWidth = 1.5;
            inviteCardLayer.cornerRadius = 10.0;
            inviteCardLayer.alignmentMode = kCAAlignmentCenter;
            inviteCardLayer.contentsScale = scale;
            [parent addSublayer:inviteCardLayer];
        }
        if (inviteCardLayer && inviteOverlayDirty) {
            inviteOverlayDirty = NO;
            [CATransaction begin]; [CATransaction setDisableActions:YES];
            inviteCardLayer.contentsScale = scale;
            inviteCardLayer.hidden = !inviteOverlayVisible;
            if (inviteOverlayVisible && inviteOverlayText.length) {
                inviteCardLayer.string = [NSString stringWithFormat:@"\n%@", inviteOverlayText];
                CGFloat w = fmin(parent.bounds.size.width - 80.0, 520.0);
                CGFloat h = 152.0;
                inviteCardLayer.frame = NSMakeRect((parent.bounds.size.width - w) * 0.5, (parent.bounds.size.height - h) * 0.5, w, h);
            }
            [CATransaction commit];
        }
    }
    if (!chatLogLayer && (chatVersion || chatOpen)) {
        chatLogLayer = [CATextLayer layer];
        chatLogLayer.wrapped = YES;
        chatLogLayer.truncationMode = kCATruncationStart;
        chatLogLayer.backgroundColor = [NSColor colorWithRed:0.08 green:0.06 blue:0.07 alpha:0.60].CGColor;
        chatLogLayer.cornerRadius = 7.0;
        chatLogLayer.contentsScale = scale;
        chatLogLayer.frame = NSMakeRect(12, 42, 340, 140);
        chatLogLayer.opacity = 0.0;
        [parent addSublayer:chatLogLayer];

        chatInputLayer = [CATextLayer layer];
        chatInputLayer.font = (__bridge CFTypeRef)@"HelveticaNeue-Medium";
        chatInputLayer.fontSize = 13.0;
        chatInputLayer.foregroundColor = [NSColor colorWithRed:0.98 green:0.91 blue:0.80 alpha:1.0].CGColor;
        chatInputLayer.backgroundColor = [NSColor colorWithRed:0.08 green:0.06 blue:0.07 alpha:0.88].CGColor;
        chatInputLayer.borderColor = [NSColor colorWithRed:1.00 green:0.82 blue:0.52 alpha:0.85].CGColor;
        chatInputLayer.borderWidth = 1.0;
        chatInputLayer.cornerRadius = 6.0;
        chatInputLayer.contentsScale = scale;
        chatInputLayer.frame = NSMakeRect(12, 12, 340, 24);
        chatInputLayer.hidden = YES;
        [parent addSublayer:chatInputLayer];
    }
    if (!chatLogLayer) return;

    NSArray<NSString *> *snapshot = nil;
    double lastActive = 0;
    BOOL hasLines = NO;
    pthread_mutex_lock(&chatLock);
    if (chatVersion != chatRenderedVersion) {
        snapshot = [chatLines copy];
        chatRenderedVersion = chatVersion;
    }
    lastActive = chatLastActive;
    hasLines = chatLines.count > 0;
    pthread_mutex_unlock(&chatLock);

    double age = CACurrentMediaTime() - lastActive;
    float targetOpacity = (hasLines && (chatOpen || age < 8.0)) ? 1.0f : 0.0f;

    if (snapshot || chatInputDirty || chatLogLayer.opacity != targetOpacity) {
        [CATransaction begin];
        [CATransaction setDisableActions:YES];
        chatLogLayer.contentsScale = scale;
        chatInputLayer.contentsScale = scale;
        if (snapshot) {
            NSAttributedString *attr = formatChatLines(snapshot);
            chatLogLayer.string = attr;
            CGRect rect = [attr boundingRectWithSize:NSMakeSize(328.0, 1000.0)
                                             options:NSStringDrawingUsesLineFragmentOrigin | NSStringDrawingUsesFontLeading];
            CGFloat h = fmin(156.0, fmax(24.0, ceil(rect.size.height) + 12.0));
            chatLogLayer.frame = NSMakeRect(12, 42, 340, h);
        }
        chatLogLayer.opacity = targetOpacity;
        if (chatInputDirty) {
            chatInputLayer.hidden = !chatOpen;
            if (chatOpen) chatInputLayer.string = [NSString stringWithFormat:@" Say: %@_", chatDraft ?: @""];
            chatInputDirty = NO;
        }
        [CATransaction commit];
    }
}
