#import <CoreGraphics/CoreGraphics.h>
#import <EventKit/EventKit.h>
#import <Foundation/Foundation.h>
#import <math.h>

static void writeJSON(NSDictionary *obj) {
    NSError *err = nil;
    NSData *data = [NSJSONSerialization dataWithJSONObject:obj options:0 error:&err];
    if (!data) {
        fputs("{\"ok\":false,\"error\":\"json_encode\"}\n", stdout);
        return;
    }
    fwrite(data.bytes, 1, data.length, stdout);
    fputc('\n', stdout);
    fflush(stdout);
}

static NSString *hexColor(CGColorRef cg) {
    if (!cg) return @"";
    CGColorSpaceRef srgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
    CGColorRef conv = srgb ? CGColorCreateCopyByMatchingToColorSpace(srgb, kCGRenderingIntentDefault, cg, NULL) : NULL;
    if (srgb) CGColorSpaceRelease(srgb);
    CGColorRef src = conv ? conv : cg;
    size_t n = CGColorGetNumberOfComponents(src);
    const CGFloat *c = CGColorGetComponents(src);
    NSString *res = @"";
    if (n >= 3) {
        int r = (int)lround(fmin(fmax(c[0], 0.0), 1.0) * 255.0);
        int g = (int)lround(fmin(fmax(c[1], 0.0), 1.0) * 255.0);
        int b = (int)lround(fmin(fmax(c[2], 0.0), 1.0) * 255.0);
        res = [NSString stringWithFormat:@"#%02x%02x%02x", r, g, b];
    } else if (n == 2) {
        int v = (int)lround(fmin(fmax(c[0], 0.0), 1.0) * 255.0);
        res = [NSString stringWithFormat:@"#%02x%02x%02x", v, v, v];
    }
    if (conv) CGColorRelease(conv);
    return res;
}

static NSString *statusName(EKAuthorizationStatus st) {
    if (@available(macOS 14.0, *)) {
        if (st == EKAuthorizationStatusFullAccess) return @"full";
        if (st == EKAuthorizationStatusWriteOnly) return @"write_only";
    }
    switch (st) {
        case EKAuthorizationStatusNotDetermined: return @"not_determined";
        case EKAuthorizationStatusRestricted: return @"restricted";
        case EKAuthorizationStatusDenied: return @"denied";
        default: return @"full";
    }
}

static BOOL ensureAccess(EKEventStore *store, NSString **outStatus) {
    EKAuthorizationStatus st = [EKEventStore authorizationStatusForEntityType:EKEntityTypeReminder];
    if (@available(macOS 14.0, *)) {
        if (st == EKAuthorizationStatusFullAccess) {
            *outStatus = @"full";
            return YES;
        }
        if (st == EKAuthorizationStatusDenied || st == EKAuthorizationStatusRestricted || st == EKAuthorizationStatusWriteOnly) {
            *outStatus = statusName(st);
            return NO;
        }
        dispatch_semaphore_t sem = dispatch_semaphore_create(0);
        __block BOOL ok = NO;
        [store requestFullAccessToRemindersWithCompletion:^(BOOL granted, NSError *err) {
            (void)err;
            ok = granted;
            dispatch_semaphore_signal(sem);
        }];
        dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_SEC));
        *outStatus = statusName([EKEventStore authorizationStatusForEntityType:EKEntityTypeReminder]);
        return ok;
    } else {
        if (st == EKAuthorizationStatusAuthorized) {
            *outStatus = @"full";
            return YES;
        }
        if (st == EKAuthorizationStatusDenied || st == EKAuthorizationStatusRestricted) {
            *outStatus = statusName(st);
            return NO;
        }
        dispatch_semaphore_t sem = dispatch_semaphore_create(0);
        __block BOOL ok = NO;
        [store requestAccessToEntityType:EKEntityTypeReminder completion:^(BOOL granted, NSError *err) {
            (void)err;
            ok = granted;
            dispatch_semaphore_signal(sem);
        }];
        dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_SEC));
        *outStatus = statusName([EKEventStore authorizationStatusForEntityType:EKEntityTypeReminder]);
        return ok;
    }
}

static int cmdList(EKEventStore *store) {
    NSArray<EKCalendar *> *cals = [store calendarsForEntityType:EKEntityTypeReminder];
    NSPredicate *pred = [store predicateForIncompleteRemindersWithDueDateStarting:nil ending:nil calendars:cals];
    dispatch_semaphore_t sem = dispatch_semaphore_create(0);
    __block NSArray<EKReminder *> *reminders = nil;
    [store fetchRemindersMatchingPredicate:pred completion:^(NSArray<EKReminder *> *found) {
        reminders = found ?: @[];
        dispatch_semaphore_signal(sem);
    }];
    if (dispatch_semaphore_wait(sem, dispatch_time(DISPATCH_TIME_NOW, 15 * NSEC_PER_SEC)) != 0) {
        writeJSON(@{@"ok": @NO, @"authorized": @YES, @"status": @"full", @"error": @"timeout"});
        return 1;
    }

    NSMutableDictionary<NSString *, NSNumber *> *counts = [NSMutableDictionary dictionary];
    NSMutableDictionary<NSString *, NSDictionary *> *calMap = [NSMutableDictionary dictionary];
    NSMutableArray *listArr = [NSMutableArray arrayWithCapacity:cals.count];

    for (EKReminder *r in reminders) {
        NSString *cid = r.calendar.calendarIdentifier ?: @"";
        counts[cid] = @([counts[cid] integerValue] + 1);
    }

    for (EKCalendar *c in cals) {
        NSString *cid = c.calendarIdentifier ?: @"";
        NSString *name = c.title ?: @"";
        NSString *color = hexColor(c.CGColor);
        NSString *source = c.source.title ?: @"";
        NSDictionary *info = @{
            @"id": cid,
            @"name": name,
            @"color": color,
            @"source": source,
            @"count": counts[cid] ?: @0,
        };
        calMap[cid] = info;
        [listArr addObject:info];
    }

    NSMutableArray *itemArr = [NSMutableArray arrayWithCapacity:reminders.count];
    for (EKReminder *r in reminders) {
        NSString *rid = r.calendarItemIdentifier ?: @"";
        NSString *cid = r.calendar.calendarIdentifier ?: @"";
        NSDictionary *cinfo = calMap[cid];
        NSDateComponents *dc = r.dueDateComponents;
        NSString *day = @"";
        NSString *tm = @"";
        if (dc && dc.year != NSDateComponentUndefined && dc.month != NSDateComponentUndefined && dc.day != NSDateComponentUndefined) {
            day = [NSString stringWithFormat:@"%04ld-%02ld-%02ld", (long)dc.year, (long)dc.month, (long)dc.day];
            if (dc.hour != NSDateComponentUndefined && dc.minute != NSDateComponentUndefined) {
                tm = [NSString stringWithFormat:@"%02ld:%02ld", (long)dc.hour, (long)dc.minute];
            }
        }
        NSInteger rawP = (NSInteger)r.priority;
        NSInteger prio = (rawP >= 1 && rawP <= 4) ? 1 : (rawP == 5 ? 2 : (rawP >= 6 && rawP <= 9 ? 3 : 0));
        NSString *notes = r.notes ?: @"";
        [itemArr addObject:@{
            @"id": rid,
            @"title": r.title ?: @"",
            @"list_id": cid,
            @"list": cinfo[@"name"] ?: (r.calendar.title ?: @""),
            @"color": cinfo[@"color"] ?: @"",
            @"day": day,
            @"time": tm,
            @"priority": @(prio),
            @"has_notes": @(notes.length > 0),
        }];
    }

    writeJSON(@{
        @"ok": @YES,
        @"authorized": @YES,
        @"status": @"full",
        @"lists": listArr,
        @"items": itemArr,
    });
    return 0;
}

static int cmdSetCompleted(EKEventStore *store, NSString *rid, BOOL completed) {
    if (!rid.length) {
        writeJSON(@{@"ok": @NO, @"error": @"missing_id"});
        return 1;
    }
    EKCalendarItem *item = [store calendarItemWithIdentifier:rid];
    if (!item || ![item isKindOfClass:[EKReminder class]]) {
        writeJSON(@{@"ok": @NO, @"error": @"not_found"});
        return 1;
    }
    EKReminder *rem = (EKReminder *)item;
    rem.completed = completed;
    rem.completionDate = completed ? [NSDate date] : nil;
    NSError *err = nil;
    if (![store saveReminder:rem commit:YES error:&err]) {
        writeJSON(@{@"ok": @NO, @"error": err.localizedDescription ?: @"save_failed"});
        return 1;
    }
    writeJSON(@{@"ok": @YES, @"id": rid, @"completed": @(completed)});
    return 0;
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSString *cmd = argc > 1 ? [NSString stringWithUTF8String:argv[1]] : @"list";
        EKEventStore *store = [[EKEventStore alloc] init];
        NSString *st = @"not_determined";
        if (!ensureAccess(store, &st)) {
            writeJSON(@{@"ok": @NO, @"authorized": @NO, @"status": st, @"error": @"denied"});
            return 2;
        }
        if ([cmd isEqualToString:@"list"]) {
            return cmdList(store);
        }
        if ([cmd isEqualToString:@"complete"] || [cmd isEqualToString:@"uncomplete"]) {
            NSString *rid = argc > 2 ? [NSString stringWithUTF8String:argv[2]] : @"";
            return cmdSetCompleted(store, rid, [cmd isEqualToString:@"complete"]);
        }
        writeJSON(@{@"ok": @NO, @"error": @"unknown_command"});
        return 1;
    }
}
