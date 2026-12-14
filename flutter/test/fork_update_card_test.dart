import 'package:flutter/material.dart';
import 'package:flutter_hbb/common/widgets/fork_update_card.dart';
import 'package:flutter_hbb/generated_bridge.dart';
import 'package:flutter_hbb/models/platform_model.dart';
import 'package:flutter_hbb/models/state_model.dart';
import 'package:flutter_test/flutter_test.dart';

class _Binding extends Fake implements RustdeskImpl {
  int checks = 0;

  @override
  String translate(
          {required String name, required String locale, dynamic hint}) =>
      name;

  @override
  Future<void> mainGetSoftwareUpdateUrl({dynamic hint}) async => checks++;
}

void main() {
  testWidgets(
      'narrow sidebar separates updates and offers only the fork download',
      (tester) async {
    final binding = _Binding();
    platformFFI.setBindingForTesting(binding);
    final status = stateGlobal.forkUpdate;
    addTearDown(status.clear);
    status.addAll({'upstream_newer': true, 'upstream': '1.5.5'});
    await tester.pumpWidget(const MaterialApp(
      home: Scaffold(body: SizedBox(width: 200, child: ForkUpdateCard())),
    ));
    expect(find.byIcon(Icons.download_rounded), findsNothing);
    expect(find.text('1.5.5'), findsOneWidget);
    status.addAll({'available': '1.5.3-gx.3', 'url': 'https://example.org'});
    await tester.pump();
    expect(find.text('1.5.5'), findsOneWidget);
    expect(tester.widget<Text>(find.text('1.5.3-gx.3')).maxLines, 1);
    expect(find.byIcon(Icons.download_rounded), findsOneWidget);
    await tester.tap(find.byTooltip('Check for updates'));
    expect(binding.checks, 1);
    await tester.pumpWidget(MaterialApp(
      theme: ThemeData.dark(),
      home: const MediaQuery(
        data: MediaQueryData(textScaler: TextScaler.linear(1.5)),
        child: Scaffold(body: SizedBox(width: 200, child: ForkUpdateCard())),
      ),
    ));
    expect(find.text('1.5.3-gx.3'), findsOneWidget);
    expect(tester.takeException(), isNull);
    status.clear();
    await tester.pump();
    expect(find.byIcon(Icons.refresh_rounded), findsNothing);
  });
}
