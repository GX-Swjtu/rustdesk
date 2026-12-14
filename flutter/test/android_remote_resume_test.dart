import 'package:flutter_hbb/common.dart';
import 'package:flutter_hbb/consts.dart';
import 'package:flutter_hbb/generated_bridge.dart' hide Display;
import 'package:flutter_hbb/models/model.dart';
import 'package:flutter_hbb/models/platform_model.dart';
import 'package:flutter_test/flutter_test.dart';

class _Binding extends Fake implements RustdeskImpl {
  int refreshes = 0;
  String keepSession = '';

  @override
  String mainGetLocalOption({required String key, dynamic hint}) {
    expect(key, kOptionAndroidKeepRemoteSession);
    return keepSession;
  }

  @override
  Future<void> sessionRefresh(
      {required SessionID sessionId,
      required int display,
      dynamic hint}) async {
    refreshes++;
  }
}

class _Session extends Fake implements FFI {
  @override
  final sessionId = SessionID('00000000-0000-4000-8000-000000000001');
  @override
  final dialogManager = OverlayDialogManager();
  @override
  bool closed = false;
  @override
  var connType = ConnType.defaultConn;
  final starts = <String>[];

  @override
  Future<bool> invokeMethod(String method, [dynamic arguments]) async {
    expect(method, 'remote_session_start');
    starts.add(arguments as String);
    return true;
  }
}

class _Model extends FfiModel {
  _Model(FFI ffi) : super(WeakReference(ffi));

  int reconnects = 0;

  @override
  void reconnect(OverlayDialogManager dialogManager, SessionID sessionId,
      bool forceRelay) {
    reconnects++;
  }
}

void main() {
  test('only an active outgoing desktop starts the service by default', () {
    final binding = _Binding();
    platformFFI.setBindingForTesting(binding);
    final session = _Session();
    final model = _Model(session);
    model.onAndroidRemoteFirstImage();
    expect(session.starts, [session.sessionId.toString()]);
    binding.keepSession = 'N';
    model.onAndroidRemoteFirstImage();
    binding.keepSession = 'Y';
    session.connType = ConnType.viewCamera;
    model.onAndroidRemoteFirstImage();
    session.connType = ConnType.defaultConn;
    session.closed = true;
    model.onAndroidRemoteFirstImage();
    expect(session.starts, hasLength(1));
  });

  testWidgets(
      'resume refreshes a live Android session and retries a lost session only once',
      (tester) async {
    final binding = _Binding();
    platformFFI.setBindingForTesting(binding);
    final session = _Session();
    final model = _Model(session);
    model.pi.displays.add(Display());
    model.pi.isSet.value = true;
    model.onAndroidRemotePause();
    model.onAndroidRemoteResume();
    await tester.pump();
    expect(binding.refreshes, 1);
    expect(model.reconnects, 0);

    model.onAndroidRemotePause();
    model.handleMsgBox({
      'type': 'restarting-show',
      'title': 'Connecting...',
      'text': '',
      'link': ''
    }, session.sessionId, 'peer');
    expect(model.reconnects, 0);
    model.onAndroidRemoteResume();
    model.onAndroidRemoteResume();
    expect(model.reconnects, 1);
    expect(binding.refreshes, 1);

    model.onAndroidRemotePause();
    model.handleMsgBox({
      'type': 'error',
      'title': 'Connection Error',
      'text': 'Failed to connect to rendezvous server',
      'hasRetry': 'false',
      'link': ''
    }, session.sessionId, 'peer');
    expect(model.reconnects, 1);
    model.onAndroidRemoteResume();
    expect(model.reconnects, 2);

    model.onAndroidRemotePause();
    model.handleMsgBox({
      'type': 'error',
      'title': 'Connection Error',
      'text': 'Timeout',
      'hasRetry': 'true',
      'link': ''
    }, session.sessionId, 'peer');
    session.closed = true;
    model.onAndroidRemoteResume();
    expect(model.reconnects, 2);
  });
}
