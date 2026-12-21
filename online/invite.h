#import <Cocoa/Cocoa.h>
static NSArray<NSString *> *inviteParts;
static NSString *inviteOverlayText;
static BOOL inviteOverlayVisible, inviteOverlayDirty;

static void copyInviteLink(void) {
    if (inviteParts.count != 3) return;
    NSPasteboard *pb = NSPasteboard.generalPasteboard;
    [pb clearContents];
    [pb setString:inviteParts[0] forType:NSPasteboardTypeString];
}

void inviteLAN(const char *link) {
 @autoreleasepool {
   if (link) {
     inviteParts = [[NSString stringWithUTF8String:link] componentsSeparatedByString:@"\n"];
     if (inviteParts.count != 3) return;
     NSString *lanURL = inviteParts[0], *address = inviteParts[1], *pin = inviteParts[2];
     NSString *fmtPin = pin.length == 6 ? [NSString stringWithFormat:@"%@ %@", [pin substringToIndex:3], [pin substringFromIndex:3]] : pin;
     if ([lanURL hasPrefix:@"https://"]) {
       inviteOverlayText = [NSString stringWithFormat:@"ONLINE ROOM  ·  INVITE (LINK COPIED)\n\n%@\n\nShare privately with up to 2 friends (Chrome).\nPress Cmd+I to hide  ·  Esc to dismiss", lanURL];
     } else {
       inviteOverlayText = [NSString stringWithFormat:@"LAN ROOM  ·  INVITE (LINK COPIED)\n\nAddress:  %@\nCode:  %@\n\nPress Cmd+I to hide  ·  Esc to dismiss", address, fmtPin];
     }
     copyInviteLink();
     inviteOverlayVisible = YES;
     inviteOverlayDirty = YES;
     return;
   }
   if (inviteParts.count != 3) return;
   inviteOverlayVisible = !inviteOverlayVisible;
   if (inviteOverlayVisible) copyInviteLink();
   inviteOverlayDirty = YES;
 }
}
void lanError(const char *msg) {
 @autoreleasepool {
  [NSApplication sharedApplication];
  [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
  [NSApp activateIgnoringOtherApps:YES];
  NSAlert *a=[NSAlert new];
  a.messageText=@"EX3 multiplayer could not start";
  a.informativeText=[NSString stringWithUTF8String:msg];
  [a runModal];
 }
}

int playMode(void) {
 @autoreleasepool {
  [NSApplication sharedApplication];
  [NSApp setActivationPolicy:NSApplicationActivationPolicyRegular];
  [NSApp activateIgnoringOtherApps:YES];
  NSMenu *menu=[NSMenu new];
  NSMenuItem *edit=[menu addItemWithTitle:@"Edit" action:nil keyEquivalent:@""];
  edit.submenu=[[NSMenu alloc] initWithTitle:@"Edit"];
  [edit.submenu addItemWithTitle:@"Paste" action:@selector(paste:) keyEquivalent:@"v"];
  [edit.submenu addItemWithTitle:@"Select All" action:@selector(selectAll:) keyEquivalent:@"a"];
  NSApp.mainMenu=menu;
  for (;;) {
   NSAlert *a=[NSAlert new];
   a.messageText=@"Ragnarok Battle Offline";
   a.informativeText=@"Play solo or invite up to two friends. LAN uses your local network. Host Online (beta) opens a temporary public Pinggy tunnel (60 minutes) for game video, audio and controls. Anyone with the full link can join. Multiplayer saves are separate.";
   for(NSString *title in @[@"Play Offline",@"Host LAN",@"Host Online",@"Join Online",@"Quit"])
     [a addButtonWithTitle:title];
   a.buttons.lastObject.keyEquivalent=@"\e";
   NSInteger choice=[a runModal]-NSAlertFirstButtonReturn;
   if(choice!=3)return choice>=0 && choice<=2 ? (int)choice : 4;
   NSAlert *j=[NSAlert new];
   j.messageText=@"Join Online";
   j.informativeText=@"Paste the full invitation from a trusted host to open the game in Chrome.";
   NSTextField *f=[[NSTextField alloc] initWithFrame:NSMakeRect(0,0,390,28)];
   f.placeholderString=@"https://rbo-ex3-lobby.rbo-coop.workers.dev/r/…/?room=…";
   j.accessoryView=f;
   j.window.initialFirstResponder=f;
   [j addButtonWithTitle:@"Join"];
   [j addButtonWithTitle:@"Back"];
   if([j runModal]!=NSAlertFirstButtonReturn)continue;
   NSString *link=[f.stringValue stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
   if([link rangeOfString:@"^https://([a-z0-9-]+[.](free[.]pinggy[.]net|run[.]pinggy-free[.]link|trycloudflare[.]com)|[a-z0-9.-]+/r/[A-HJ-NP-Z2-9]{5})/\\?room=[A-Za-z0-9_-]{24}$" options:NSRegularExpressionSearch].location!=NSNotFound){
     NSURL *chrome=[NSWorkspace.sharedWorkspace URLForApplicationWithBundleIdentifier:@"com.google.Chrome"];
     if(chrome){
       NSTask *task=[NSTask new];
       task.executableURL=[NSURL fileURLWithPath:@"/usr/bin/open"];
       task.arguments=@[@"-b",@"com.google.Chrome",link];
       if([task launchAndReturnError:nil]){[task waitUntilExit];if(!task.terminationStatus)return 4;}
     }
     if([NSWorkspace.sharedWorkspace openURL:[NSURL URLWithString:link]])return 4;
   }
   NSAlert *bad=[NSAlert new];bad.messageText=@"Could not open the invitation. Check the full link including the part after #.";[bad runModal];
  }
 }
}
