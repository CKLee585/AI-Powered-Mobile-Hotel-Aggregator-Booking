import 'package:cp2/core/navigation/safe_external_redirection.dart';
import 'package:cp2/core/navigation/google_provider_search.dart';
import 'package:cp2/core/security/provider_url_validator.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  final binding = TestWidgetsFlutterBinding.ensureInitialized();
  const googleChannel = MethodChannel('herewego/external_search');
  setUp(() => binding.defaultBinaryMessenger
      .setMockMethodCallHandler(googleChannel, (_) async => false));
  tearDown(() => binding.defaultBinaryMessenger
      .setMockMethodCallHandler(googleChannel, null));
  for (final provider in trustedProviderHosts.entries) {
    for (final host in provider.value) {
      test('allows exact HTTPS host $host', () {
        expect(
            validateProviderRedirectUrl('https://$host/hotel?a=1',
                    providerName: provider.key)
                .host,
            host);
      });
    }
  }
  for (final url in [
    'http://www.agoda.com/hotel',
    'https://agoda.com.evil.test',
    'https://evilagoda.com',
    'https://user@agoda.com',
    'https://agoda.com@evil.test',
    'https://my.agoda.com',
    'https://agoda.com:8080',
    'https://agoda.com./hotel',
    'intent://agoda.com',
    'javascript:alert(1)',
    '//agoda.com',
    'https://agoda.com\\@evil.test',
    'https://agoda.com/\npath',
    'https://%61goda.com',
    'https://www.google.com/search?q=agoda',
    'https://trivago.com/',
    'https://www.trivago.com/',
    'https://trivago.com.evil.test',
    'https://my.trivago.com',
  ]) {
    test('rejects unsafe or unsupported redirect $url', () {
      expect(() => validateProviderRedirectUrl(url), throwsFormatException);
    });
  }
  test('provider label must match its host', () {
    expect(
        () => validateProviderRedirectUrl('https://www.trip.com/hotels',
            providerName: 'Agoda'),
        throwsFormatException);
  });

  Widget page({String url = 'https://www.agoda.com/hotel/test'}) => MaterialApp(
      home: Scaffold(
          body: Builder(
              builder: (context) => TextButton(
                  onPressed: () => showSafeRedirectionDialog(
                      context, 'Agoda', 'Example Hotel', url),
                  child: const Text('Open provider')))));
  const channel = MethodChannel('plugins.flutter.io/url_launcher');

  testWidgets('expired quote dialog cannot open a stale promotional offer',
      (tester) async {
    var launches = 0;
    binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, (_) async {
      launches++;
      return true;
    });
    addTearDown(() =>
        binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, null));
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                      onPressed: () => showSafeRedirectionDialog(context,
                          'Agoda', 'Hotel', 'https://www.agoda.com/hotel/test',
                          quoteSummary: 'Member rate MYR 300',
                          quoteExpiresAt: DateTime.now()
                              .subtract(const Duration(seconds: 1))),
                      child: const Text('Open provider'),
                    )))));
    await tester.tap(find.text('Open provider'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Open website'));
    await tester.pumpAndSettle();
    expect(launches, 0);
    expect(find.textContaining('This quote has expired'), findsOneWidget);
  });

  testWidgets('Cancel never invokes the external launcher', (tester) async {
    var calls = 0;
    tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel,
        (_) async {
      calls++;
      return true;
    });
    addTearDown(() => tester.binding.defaultBinaryMessenger
        .setMockMethodCallHandler(channel, null));
    await tester.pumpWidget(page());
    await tester.tap(find.text('Open provider'));
    await tester.pumpAndSettle();
    expect(find.text('www.agoda.com'), findsOneWidget);
    expect(find.textContaining('does not process payments'), findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(calls, 0);
    expect(find.byType(AlertDialog), findsNothing);
  });

  testWidgets('unsafe link shows a useful message without a dialog or launch',
      (tester) async {
    await tester.pumpWidget(page(url: 'https://agoda.com.evil.test'));
    await tester.tap(find.text('Open provider'));
    await tester.pump();
    expect(find.textContaining('This link was blocked'), findsOneWidget);
    expect(find.byType(AlertDialog), findsNothing);
  });

  for (final failWithException in [false, true]) {
    testWidgets('launch failure is recoverable (exception=$failWithException)',
        (tester) async {
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel,
          (call) async {
        expect(call.method, 'launch');
        expect(call.arguments['useSafariVC'], isFalse);
        expect(call.arguments['useWebView'], isFalse);
        if (failWithException) throw PlatformException(code: 'NO_HANDLER');
        return false;
      });
      addTearDown(() => tester.binding.defaultBinaryMessenger
          .setMockMethodCallHandler(channel, null));
      await tester.pumpWidget(page());
      await tester.tap(find.text('Open provider'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Open website'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Could not open Agoda'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets('dialog fits a small Android viewport and large text',
      (tester) async {
    tester.view.physicalSize = const Size(360, 640);
    tester.view.devicePixelRatio = 1;
    tester.platformDispatcher.textScaleFactorTestValue = 1.5;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(MediaQuery(
        data: const MediaQueryData(textScaler: TextScaler.linear(1.5)),
        child: page()));
    await tester.tap(find.text('Open provider'));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.text('Open website'), findsOneWidget);
  });

  for (final succeeds in [true, false]) {
    testWidgets(
        'Google action uses the Google app, not Chrome (success=$succeeds)',
        (tester) async {
      final launches = <MethodCall>[];
      tester.binding.defaultBinaryMessenger
          .setMockMethodCallHandler(googleChannel, (call) async {
        if (call.method == 'isGoogleSearchAvailable') return true;
        launches.add(call);
        return succeeds;
      });
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(channel,
          (_) async => fail('Google action must not launch a browser'));
      addTearDown(() {
        tester.binding.defaultBinaryMessenger
            .setMockMethodCallHandler(googleChannel, null);
        tester.binding.defaultBinaryMessenger
            .setMockMethodCallHandler(channel, null);
      });
      tester.view.physicalSize = const Size(360, 640);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(page());
      await tester.tap(find.text('Open provider'));
      await tester.pumpAndSettle();
      expect(launches, isEmpty);
      expect(find.textContaining('Dates and guests must be entered'),
          findsOneWidget);
      await tester.tap(find.text('Search with Google'));
      await tester.pumpAndSettle();
      expect(launches.single.method, 'searchGoogle');
      expect(launches.single.arguments['query'],
          '"Example Hotel" site:www.agoda.com');
      if (!succeeds) {
        expect(find.textContaining('Google search could not open'),
            findsOneWidget);
      }
      expect(tester.takeException(), isNull);
    });
  }

  test('Google path still rejects an unsafe provider destination', () async {
    await expectLater(
        searchProviderWithGoogleApp(
            'Agoda', 'Hotel', 'https://agoda.com.evil.test/'),
        throwsFormatException);
  });

  testWidgets('missing property never opens a blank provider homepage',
      (tester) async {
    final launches = <MethodCall>[];
    binding.defaultBinaryMessenger.setMockMethodCallHandler(channel,
        (call) async {
      launches.add(call);
      return true;
    });
    addTearDown(() =>
        binding.defaultBinaryMessenger.setMockMethodCallHandler(channel, null));
    await tester.pumpWidget(MaterialApp(
        home: Scaffold(
            body: Builder(
                builder: (context) => TextButton(
                    onPressed: () => showSafeRedirectionDialog(
                        context,
                        'Agoda',
                        'Island Shangri-La, Hong Kong',
                        'https://www.agoda.com/',
                        propertyLinkAvailable: false),
                    child: const Text('Open provider'))))));
    await tester.tap(find.text('Open provider'));
    await tester.pumpAndSettle();
    expect(
        tester
            .widget<ButtonStyleButton>(find
                .ancestor(
                    of: find.text('Open website'),
                    matching:
                        find.byWidgetPredicate((w) => w is ButtonStyleButton))
                .first)
            .onPressed,
        isNull);
    await tester.tap(find.text('Search with Google'));
    await tester.pumpAndSettle();
    final launched = Uri.parse(launches.single.arguments['url'] as String);
    expect(launched.host, 'www.google.com');
    expect(launched.queryParameters['q'],
        '"Island Shangri-La, Hong Kong" site:www.agoda.com');
  });
}
