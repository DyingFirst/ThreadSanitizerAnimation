; ModuleID = 'race_demo.c'
source_filename = "race_demo.c"
target datalayout = "e-m:o-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-n32:64-S128-Fn32"
target triple = "arm64-apple-macosx26.0.0"

@counter = global i32 0, align 8
@.str = private unnamed_addr constant [12 x i8] c"counter=%d\0A\00", align 1
@llvm.used = appending global [1 x ptr] [ptr @tsan.module_ctor], section "llvm.metadata"
@llvm.global_ctors = appending global [1 x { i32, ptr, ptr }] [{ i32, ptr, ptr } { i32 0, ptr @tsan.module_ctor, ptr null }]

; Function Attrs: noinline nounwind optnone sanitize_thread ssp uwtable
define ptr @worker(ptr noundef %0) #0 {
  %2 = call ptr @llvm.returnaddress(i32 0)
  call void @__tsan_func_entry(ptr %2)
  %3 = alloca ptr, align 8
  %4 = alloca i32, align 4
  store ptr %0, ptr %3, align 8
  store i32 0, ptr %4, align 4
  br label %5

5:                                                ; preds = %11, %1
  %6 = load i32, ptr %4, align 4
  %7 = icmp slt i32 %6, 4
  br i1 %7, label %8, label %14

8:                                                ; preds = %5
  %9 = load i32, ptr @counter, align 8
  %10 = add nsw i32 %9, 1
  call void @__tsan_write4(ptr @counter)
  store i32 %10, ptr @counter, align 8
  br label %11

11:                                               ; preds = %8
  %12 = load i32, ptr %4, align 4
  %13 = add nsw i32 %12, 1
  store i32 %13, ptr %4, align 4
  br label %5, !llvm.loop !7

14:                                               ; preds = %5
  call void @__tsan_func_exit()
  ret ptr null
}

; Function Attrs: noinline nounwind optnone sanitize_thread ssp uwtable
define i32 @main() #0 {
  %1 = call ptr @llvm.returnaddress(i32 0)
  call void @__tsan_func_entry(ptr %1)
  %2 = alloca i32, align 4
  %3 = alloca ptr, align 8
  %4 = alloca ptr, align 8
  store i32 0, ptr %2, align 4
  %5 = call i32 @pthread_create(ptr noundef %3, ptr noundef null, ptr noundef @worker, ptr noundef null)
  %6 = call i32 @pthread_create(ptr noundef %4, ptr noundef null, ptr noundef @worker, ptr noundef null)
  call void @__tsan_read8(ptr %3)
  %7 = load ptr, ptr %3, align 8
  %8 = call i32 @"\01_pthread_join"(ptr noundef %7, ptr noundef null)
  call void @__tsan_read8(ptr %4)
  %9 = load ptr, ptr %4, align 8
  %10 = call i32 @"\01_pthread_join"(ptr noundef %9, ptr noundef null)
  call void @__tsan_read4(ptr @counter)
  %11 = load i32, ptr @counter, align 8
  %12 = call i32 (ptr, ...) @printf(ptr noundef @.str, i32 noundef %11)
  call void @__tsan_func_exit()
  ret i32 0
}

declare i32 @pthread_create(ptr noundef, ptr noundef, ptr noundef, ptr noundef) #1

declare i32 @"\01_pthread_join"(ptr noundef, ptr noundef) #1

declare i32 @printf(ptr noundef, ...) #1

declare void @__tsan_init()

; Function Attrs: nounwind uwtable
define internal void @tsan.module_ctor() #2 {
  call void @__tsan_init()
  ret void
}

declare void @__tsan_func_entry(ptr) #3
declare void @__tsan_func_exit() #3
declare void @__tsan_read4(ptr) #3
declare void @__tsan_write4(ptr) #3
declare void @__tsan_read8(ptr) #3
