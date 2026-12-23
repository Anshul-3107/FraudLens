import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:provider/provider.dart';

import '../../config/app_theme.dart';
import '../../providers/alert_provider.dart';
import '../../providers/card_provider.dart';
import '../../providers/dashboard_provider.dart';
import '../../providers/transaction_provider.dart';
import '../../services/notification_listener_service.dart';
import '../../services/upi_parser.dart';
import '../../widgets/richie_mark.dart';
import '../chat/richie_chat_sheet.dart';
import '../alerts/alerts_list_screen.dart';
import '../dashboard/dashboard_screen.dart';
import '../transactions/transactions_list_screen.dart';

class AppShell extends StatefulWidget {
  const AppShell({super.key});

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> with WidgetsBindingObserver {
  final _history = <int>[0];
  int get _currentIndex => _history.last;
  final _homeScroll = ScrollController();

  DateTime? _lastBackPress;
  StreamSubscription<ParsedUpiNotification>? _notificationSub;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _initNotificationListener();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      NotificationListenerService.instance.syncPendingEvents();
    }
  }

  void _initNotificationListener() {
    _notificationSub = NotificationListenerService.instance.onUpiPaymentCaptured
        .listen((upiPayment) {
          if (!mounted) return;
          _handleAutoCapturedPayment(upiPayment);
        });

    WidgetsBinding.instance.addPostFrameCallback((_) async {
      await NotificationListenerService.instance.syncPendingEvents();
      // Home owns the dismissible setup prompt. Do not cover other tabs
      // with a second permission prompt at startup.
      final locGranted = await NotificationListenerService.instance
          .isLocationPermissionGranted();
      if (!locGranted) {
        await NotificationListenerService.instance.requestLocationPermission();
      }
    });
  }

  Future<void> _handleAutoCapturedPayment(
    ParsedUpiNotification upiPayment,
  ) async {
    final txnProvider = context.read<TransactionProvider>();
    final alertProvider = context.read<AlertProvider>();
    final dashProvider = context.read<DashboardProvider>();
    final cardProvider = context.read<CardProvider>();

    try {
      Map<String, dynamic>? locationData;
      try {
        locationData = await NotificationListenerService.instance
            .getCurrentLocation();
      } catch (_) {}

      final double? lat =
          locationData != null && locationData['latitude'] is num
          ? (locationData['latitude'] as num).toDouble()
          : null;
      final double? lon =
          locationData != null && locationData['longitude'] is num
          ? (locationData['longitude'] as num).toDouble()
          : null;
      final String? locName = locationData?['city'] as String?;

      final res = await txnProvider.processNotification(
        amount: upiPayment.amount,
        merchant: upiPayment.merchant,
        category: upiPayment.inferredCategory,
        last4: upiPayment.last4,
        bankName: upiPayment.bankName,
        packageName: upiPayment.packageName,
        source: upiPayment.source,
        txnType: upiPayment.txnType,
        currency: upiPayment.currency,
        merchLat: lat,
        merchLong: lon,
        locationName: locName,
      );

      final scoring = res['scoring'] as Map<String, dynamic>? ?? {};
      final bool isFlagged = scoring['flagged'] == true;
      final bool isRegistered = scoring['is_registered_account'] == true;

      await alertProvider.loadAlerts(page: 1);
      await dashProvider.loadSummary();
      await cardProvider.loadCards();

      if (!mounted) return;

      final sourceLabel = upiPayment.source == 'sms' ? 'Bank SMS' : 'UPI';
      final bool isReceived = upiPayment.isReceived;
      final colors = AppColors.of(context);
      final accent = isFlagged
          ? colors.riskCritical
          : (isReceived ? colors.riskLow : colors.primarySoft);

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          duration: const Duration(seconds: 5),
          behavior: SnackBarBehavior.floating,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
            side: BorderSide(color: accent.withValues(alpha: 0.4), width: 1.2),
          ),
          backgroundColor: colors.surface,
          content: Row(
            children: [
              Container(
                width: 34,
                height: 34,
                decoration: BoxDecoration(
                  color: accent.withValues(alpha: 0.14),
                  shape: BoxShape.circle,
                ),
                child: Icon(
                  isFlagged
                      ? Icons.warning_amber_rounded
                      : (isReceived
                            ? Icons.south_west_rounded
                            : Icons.check_circle_outline_rounded),
                  color: accent,
                  size: 18,
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      isFlagged
                          ? 'Unusual payment detected'
                          : (isReceived
                                ? 'Money received ($sourceLabel)'
                                : 'Payment recorded ($sourceLabel)'),
                      style: TextStyle(
                        fontWeight: FontWeight.w700,
                        fontSize: 13.5,
                        color: colors.textPrimary,
                      ),
                    ),
                    Text(
                      '₹${upiPayment.amount.toStringAsFixed(2)} ${isReceived ? 'from' : 'to'} ${upiPayment.merchant}'
                      '${!isRegistered ? ' · Detected account' : ''}',
                      style: TextStyle(
                        fontSize: 12,
                        color: colors.textSecondary,
                      ),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ),
              ),
            ],
          ),
          action: SnackBarAction(
            label: isFlagged ? 'Review' : 'View',
            textColor: accent,
            onPressed: () => _onTabSelected(isFlagged ? 2 : 1),
          ),
        ),
      );
    } catch (_) {}
  }

  @override
  void dispose() {
    _homeScroll.dispose();
    WidgetsBinding.instance.removeObserver(this);
    _notificationSub?.cancel();
    super.dispose();
  }

  void _onTabSelected(int index) {
    if (index < 0 || index >= 3) return;
    if (index == 0 && _homeScroll.hasClients) _homeScroll.jumpTo(0);
    if (_currentIndex == index) return;
    _lastBackPress = null;
    setState(() {
      if (index == 0) {
        _history.removeRange(1, _history.length);
      } else {
        _history.add(index);
      }
    });
  }

  void _handleSystemBack(bool didPop, Object? result) {
    if (didPop || !mounted) return;

    if (_currentIndex != 0) {
      _lastBackPress = null;
      setState(() => _history.removeLast());
      return;
    }

    final now = DateTime.now();
    final lastPress = _lastBackPress;

    if (lastPress != null &&
        now.difference(lastPress) <= const Duration(seconds: 2)) {
      _lastBackPress = null;
      SystemNavigator.pop();
      return;
    }

    _lastBackPress = now;

    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        const SnackBar(
          content: Text('Press back again to exit FraudLens'),
          duration: Duration(seconds: 2),
        ),
      );
  }

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    return PopScope<Object?>(
      canPop: false,
      onPopInvokedWithResult: _handleSystemBack,
      child: Scaffold(
        backgroundColor: colors.background,
        body: _FadeIndexedStack(
          index: _currentIndex,
          children: [
            DashboardScreen(
              onNavigateTab: _onTabSelected,
              scrollController: _homeScroll,
            ),
            TransactionsListScreen(onHome: () => _onTabSelected(0)),
            AlertsListScreen(onHome: () => _onTabSelected(0)),
          ],
        ),
        floatingActionButton: FloatingActionButton(
          tooltip: 'Ask Richie',
          backgroundColor: const Color(0xFF302A22),
          shape: const CircleBorder(side: BorderSide(color: Color(0xFFBA985E))),
          onPressed: () => RichieChatSheet.show(context),
          child: const RichieMark(size: 32),
        ),
      ),
    );
  }
}

class _FadeIndexedStack extends StatefulWidget {
  final int index;
  final List<Widget> children;

  const _FadeIndexedStack({required this.index, required this.children});

  @override
  State<_FadeIndexedStack> createState() => _FadeIndexedStackState();
}

class _FadeIndexedStackState extends State<_FadeIndexedStack>
    with SingleTickerProviderStateMixin {
  late final AnimationController _controller;
  late final Animation<double> _animation;

  @override
  void initState() {
    super.initState();
    _controller = AnimationController(
      vsync: this,
      duration: const Duration(milliseconds: 160),
    );
    _animation = CurvedAnimation(
      parent: _controller,
      curve: Curves.easeOutCubic,
    );
    _controller.forward();
  }

  @override
  void didUpdateWidget(_FadeIndexedStack oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.index != oldWidget.index) {
      _controller.forward(from: 0.0);
    }
  }

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) {
      return IndexedStack(index: widget.index, children: widget.children);
    }
    return FadeTransition(
      opacity: _animation,
      child: IndexedStack(index: widget.index, children: widget.children),
    );
  }
}
