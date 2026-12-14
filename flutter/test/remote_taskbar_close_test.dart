import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_hbb/desktop/widgets/tabbar_widget.dart';
import 'package:flutter_hbb/main.dart' show kWindowId;
import 'package:flutter_hbb/models/state_model.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:window_manager/window_manager.dart';

void main() {
  testWidgets(
      'taskbar close respects cancellation and hides without restoring the remote window',
      (tester) async {
    final calls = <String>[];
    final messenger = tester.binding.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(
        const MethodChannel('mixin.one/flutter_multi_window'), (call) async {
      calls.add(call.method);
      return call.method == 'isMaximized' ? false : null;
    });
    messenger.setMockMethodCallHandler(
        const MethodChannel('mixin.one/flutter_multi_window_channel'),
        (call) async => null);
    kWindowId = 1;
    stateGlobal.showTabBar.value = false;
    addTearDown(() {
      kWindowId = null;
      stateGlobal.showTabBar.value = true;
    });
    final controller =
        DesktopTabController(tabType: DesktopTabType.remoteScreen);
    controller.state.value.tabs
        .add(TabInfo(key: 'one', label: 'one', page: const Text('Connected')));
    var confirm = false;
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: DesktopTab(
      controller: controller,
      onWindowCloseButton: () async => confirm,
    ))));
    await tester.pump(const Duration(milliseconds: 550));
    final listener = tester.state(find.byType(DesktopTab)) as WindowListener;
    listener.onWindowClose();
    await tester.pump();
    expect(find.text('Connected'), findsOneWidget);
    expect(calls, isNot(contains('hide')));
    confirm = true;
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    listener.onWindowClose();
    await tester.idle();
    await tester.pump();
    expect(find.text('Connected'), findsNothing);
    expect(calls, contains('hide'));
    expect(calls, isNot(contains('show')));
    expect(calls, isNot(contains('focus')));
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
  }, skip: !Platform.isWindows);
}
