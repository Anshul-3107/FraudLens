import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:fraudlens/services/notification_listener_service.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../config/app_theme.dart';
import '../../providers/auth_provider.dart';
import '../../providers/currency_provider.dart';
import '../../providers/dashboard_provider.dart';
import '../../services/api_client.dart';
import '../../widgets/home_button.dart';
import '../../widgets/error_view.dart';
import '../../widgets/loading_indicator.dart';
import '../../widgets/spend_chart.dart';
import 'risk_overview.dart';
import '../profile/profile_screen.dart';
import '../transactions/create_transaction_screen.dart';

class DashboardScreen extends StatefulWidget {
  final Function(int tabIndex)? onNavigateTab;

  final ScrollController? scrollController;
  const DashboardScreen({super.key, this.onNavigateTab, this.scrollController});

  @override
  State<DashboardScreen> createState() => _DashboardScreenState();
}

class _DashboardScreenState extends State<DashboardScreen>
    with WidgetsBindingObserver {
  static const String _dismissAutoCaptureKey =
      'fraudlens_hide_autocapture_banner';
  bool _notifGranted = true;
  bool _smsGranted = true;
  bool _hideAutoCaptureBanner = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<DashboardProvider>().loadSummary();
      _loadAutoCaptureStatus();
    });
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _loadAutoCaptureStatus();
    }
  }

  Future<void> _loadAutoCaptureStatus() async {
    if (kIsWeb || defaultTargetPlatform != TargetPlatform.android) {
      return;
    }
    var dismissed = _hideAutoCaptureBanner;
    try {
      final prefs = await SharedPreferences.getInstance();
      dismissed = prefs.getBool(_dismissAutoCaptureKey) ?? false;
    } catch (_) {}

    final results = await Future.wait([
      NotificationListenerService.instance.isPermissionGranted(),
      NotificationListenerService.instance.isSmsPermissionGranted(),
    ]);

    if (!mounted) return;
    setState(() {
      _hideAutoCaptureBanner = dismissed;
      _notifGranted = results[0];
      _smsGranted = results[1];
    });
  }

  Future<void> _dismissAutoCaptureBanner() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setBool(_dismissAutoCaptureKey, true);
    } catch (_) {}
    if (!mounted) return;
    setState(() => _hideAutoCaptureBanner = true);
  }

  Future<void> _enableSmsAlerts() async {
    await NotificationListenerService.instance.requestSmsPermission();
    await _loadAutoCaptureStatus();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  Widget _buildAutoCaptureBanner(BuildContext context) {
    final colors = AppColors.of(context);
    final missingBoth = !_notifGranted && !_smsGranted;
    final description = missingBoth
        ? 'Choose which payment alerts to capture. You can change access in your profile.'
        : !_notifGranted
        ? 'Enable UPI notification access to catch GPay, PhonePe, and Paytm alerts automatically.'
        : 'Enable Bank SMS access as a fallback when payment notifications are muted.';

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: colors.coral.withValues(alpha: 0.35)),
        boxShadow: colors.cardShadow,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                padding: const EdgeInsets.all(9),
                decoration: BoxDecoration(
                  gradient: LinearGradient(colors: colors.richieGradient),
                  borderRadius: BorderRadius.circular(11),
                ),
                child: const Icon(
                  Icons.radar_rounded,
                  size: 18,
                  color: Colors.white,
                ),
              ),
              const SizedBox(width: 11),
              Expanded(
                child: Text(
                  'Finish Auto-Capture Setup',
                  style: TextStyle(
                    color: colors.textPrimary,
                    fontSize: 14.5,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ),
              IconButton(
                onPressed: _dismissAutoCaptureBanner,
                icon: Icon(
                  Icons.close_rounded,
                  size: 18,
                  color: colors.textMuted,
                ),
                tooltip: 'Dismiss',
                visualDensity: VisualDensity.compact,
                padding: EdgeInsets.zero,
                constraints: const BoxConstraints(minWidth: 32, minHeight: 32),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            description,
            style: TextStyle(
              color: colors.textSecondary,
              fontSize: 12.5,
              height: 1.45,
            ),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              if (!_notifGranted)
                FilledButton.icon(
                  onPressed: () =>
                      NotificationListenerService.instance.requestPermission(),
                  style: FilledButton.styleFrom(
                    backgroundColor: colors.actionFill,
                    foregroundColor: Colors.white,
                  ),
                  icon: const Icon(
                    Icons.notifications_active_outlined,
                    size: 16,
                  ),
                  label: const Text('UPI Alerts'),
                ),
              if (!_smsGranted)
                OutlinedButton.icon(
                  onPressed: _enableSmsAlerts,
                  icon: const Icon(Icons.sms_outlined, size: 16),
                  label: const Text('Bank SMS'),
                ),
            ],
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final dashProvider = context.watch<DashboardProvider>();
    final currencyProvider = context.watch<CurrencyProvider>();
    final authProvider = context.watch<AuthProvider>();
    final summary = dashProvider.summary;
    final user = authProvider.user;

    final needsReview = (summary?.alertsByStatus.open ?? 0) > 0;
    final ink = colors.primarySoft;

    final userInitial = (user?.visibleName.isNotEmpty == true)
        ? user!.visibleName.characters.first.toUpperCase()
        : 'U';

    return Scaffold(
      backgroundColor: colors.background,
      appBar: AppBar(
        leading: FraudLensHomeButton(
          onPressed: () => widget.onNavigateTab?.call(0),
        ),
        titleSpacing: 0,
        title: Text(
          user?.visibleName.isNotEmpty == true
              ? 'Hi, ${user!.visibleName}'
              : 'FraudLens',
          overflow: TextOverflow.ellipsis,
          maxLines: 1,
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh_rounded),
            tooltip: 'Refresh',
            onPressed: () => dashProvider.loadSummary(),
          ),
          Padding(
            padding: const EdgeInsets.only(right: 12, left: 4),
            child: InkWell(
              onTap: () {
                Navigator.push(
                  context,
                  MaterialPageRoute(builder: (_) => const ProfileScreen()),
                );
              },
              borderRadius: BorderRadius.circular(20),
              child: Semantics(
                label: 'Account & Settings',
                button: true,
                child: Container(
                  padding: const EdgeInsets.all(2),
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    gradient: LinearGradient(colors: colors.richieGradient),
                  ),
                  child: CircleAvatar(
                    radius: 15,
                    backgroundColor: colors.surface,
                    backgroundImage:
                        (user?.avatarUrl != null &&
                            user!.avatarUrl!.trim().isNotEmpty)
                        ? NetworkImage(
                            user.avatarUrl!,
                            headers: ApiClient.instance.authHeaders,
                          )
                        : null,
                    onBackgroundImageError:
                        (user?.avatarUrl != null &&
                            user!.avatarUrl!.trim().isNotEmpty)
                        ? (_, _) {}
                        : null,
                    child:
                        (user?.avatarUrl == null ||
                            user!.avatarUrl!.trim().isEmpty)
                        ? Text(
                            userInitial,
                            style: TextStyle(
                              color: colors.primarySoft,
                              fontSize: 13,
                              fontWeight: FontWeight.w800,
                            ),
                          )
                        : null,
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
      body: summary == null && dashProvider.errorMessage == null
          ? const FintechLoadingIndicator(label: 'Loading overview...')
          : dashProvider.errorMessage != null && summary == null
          ? ErrorView(
              message: dashProvider.errorMessage!,
              onRetry: () => dashProvider.loadSummary(),
            )
          : RefreshIndicator(
              onRefresh: () => dashProvider.loadSummary(),
              color: colors.primarySoft,
              child: Align(
                alignment: Alignment.topCenter,
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 720),
                  child: SingleChildScrollView(
                    controller: widget.scrollController,
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 96),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        if (dashProvider.hasActiveFilters)
                          TextButton.icon(
                            onPressed: dashProvider.clearFilters,
                            icon: const Icon(Icons.close_rounded),
                            label: const Text('Clear filters'),
                          ),
                        if (summary != null)
                          RiskOverview(
                            summary: summary,
                            filtered: dashProvider.hasActiveFilters,
                            stale: dashProvider.errorMessage != null,
                            onActivity: () => widget.onNavigateTab?.call(1),
                            onAlerts: () => widget.onNavigateTab?.call(2),
                          ),
                        if (dashProvider.isLoading)
                          const LinearProgressIndicator(minHeight: 2),
                        const SizedBox(height: 14),
                        LayoutBuilder(
                          builder: (context, box) {
                            final stacked =
                                box.maxWidth < 300 ||
                                MediaQuery.textScalerOf(context).scale(14) > 18;
                            final check = FilledButton.icon(
                              style: FilledButton.styleFrom(
                                backgroundColor: ink,
                                foregroundColor: colors.isDark
                                    ? const Color(0xFF261D10)
                                    : Colors.white,
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 10,
                                  vertical: 13,
                                ),
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(16),
                                ),
                              ),
                              onPressed: () => Navigator.push(
                                context,
                                MaterialPageRoute(
                                  builder: (_) =>
                                      const CreateTransactionScreen(),
                                ),
                              ),
                              icon: const Icon(
                                Icons.add_card_rounded,
                                size: 20,
                              ),
                              label: const Text(
                                'Check Payment',
                                textAlign: TextAlign.center,
                              ),
                            );
                            final alerts = OutlinedButton.icon(
                              style: OutlinedButton.styleFrom(
                                foregroundColor: needsReview
                                    ? colors.attentionInk
                                    : colors.textPrimary,
                                backgroundColor: colors.surface,
                                side: BorderSide(
                                  color: needsReview
                                      ? colors.coral
                                      : colors.border,
                                ),
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 8,
                                  vertical: 13,
                                ),
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(16),
                                ),
                              ),
                              onPressed: () => widget.onNavigateTab?.call(2),
                              icon: Icon(
                                needsReview
                                    ? Icons.notification_important_outlined
                                    : Icons.notifications_none_rounded,
                                size: 20,
                              ),
                              label: Text(
                                needsReview ? 'Review' : 'Alerts',
                                textAlign: TextAlign.center,
                              ),
                            );
                            return stacked
                                ? Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.stretch,
                                    children: [
                                      check,
                                      const SizedBox(height: 8),
                                      alerts,
                                    ],
                                  )
                                : Row(
                                    children: [
                                      Expanded(flex: 3, child: check),
                                      const SizedBox(width: 10),
                                      Expanded(flex: 2, child: alerts),
                                    ],
                                  );
                          },
                        ),
                        const SizedBox(height: 18),
                        // Auto-Capture Onboarding Banner (Android, until both permissions granted or dismissed)
                        if (!kIsWeb &&
                            defaultTargetPlatform == TargetPlatform.android &&
                            !_hideAutoCaptureBanner &&
                            (!_notifGranted || !_smsGranted)) ...[
                          _buildAutoCaptureBanner(context),
                          const SizedBox(height: 14),
                        ],

                        Container(
                          padding: const EdgeInsets.all(18),
                          decoration: BoxDecoration(
                            color: colors.surface,
                            borderRadius: BorderRadius.circular(22),
                            border: Border.all(color: colors.border),
                            boxShadow: colors.cardShadow,
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Icon(
                                    Icons.insights_rounded,
                                    color: ink,
                                    size: 21,
                                  ),
                                  const SizedBox(width: 9),
                                  Expanded(
                                    child: Text(
                                      'Total spending',
                                      style: TextStyle(
                                        fontWeight: FontWeight.w600,
                                        color: colors.textSecondary,
                                        fontSize: 14,
                                      ),
                                    ),
                                  ),
                                  Text(
                                    currencyProvider.activeCurrency,
                                    style: TextStyle(
                                      color: ink,
                                      fontSize: 12,
                                      fontWeight: FontWeight.w700,
                                      letterSpacing: 1,
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 10),
                              FittedBox(
                                fit: BoxFit.scaleDown,
                                child: Text(
                                  currencyProvider.format(
                                    summary?.totalSpend ?? 0,
                                    isSourceUsd: summary?.isSourceUsd ?? false,
                                  ),
                                  style: TextStyle(
                                    fontSize: 32,
                                    color: colors.textPrimary,
                                    fontWeight: FontWeight.w800,
                                    letterSpacing: -1,
                                    fontFeatures: AppTheme.tabularFigures,
                                  ),
                                ),
                              ),
                              if ((summary?.totalSpend ?? 0) != 0 &&
                                  (summary?.isSourceUsd ?? false) &&
                                  currencyProvider.isConvertedFromUsd)
                                Text(
                                  'Converted from USD ${NumberFormat.decimalPattern().format(summary!.totalSpend)}',
                                  style: TextStyle(
                                    fontSize: 12,
                                    color: colors.textSecondary,
                                  ),
                                ),
                              const SizedBox(height: 16),
                              if (summary?.monthly.isNotEmpty ?? false)
                                MonthlySpendChart(
                                  monthlyData: summary!.monthly,
                                  isSourceUsd: summary.isSourceUsd,
                                )
                              else ...[
                                Divider(color: colors.border, height: 1),
                                const SizedBox(height: 16),
                                Row(
                                  children: [
                                    Icon(
                                      dashProvider.hasActiveFilters
                                          ? Icons.filter_alt_off_outlined
                                          : Icons.bar_chart_rounded,
                                      size: 36,
                                      color: ink,
                                    ),
                                    const SizedBox(width: 14),
                                    Expanded(
                                      child: Text(
                                        dashProvider.hasActiveFilters
                                            ? 'No spending matches your filters.'
                                            : 'Your first payment starts the breakdown. Compare spending once you have two months of activity.',
                                        style: TextStyle(
                                          color: colors.textSecondary,
                                          height: 1.45,
                                          fontSize: 13,
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ],
                            ],
                          ),
                        ),
                        if (summary?.byCategory.isNotEmpty ?? false) ...[
                          const SizedBox(height: 16),
                          // Top Categories
                          Container(
                            padding: const EdgeInsets.all(18),
                            decoration: BoxDecoration(
                              color: colors.surface,
                              borderRadius: BorderRadius.circular(20),
                              border: Border.all(color: colors.border),
                              boxShadow: colors.cardShadow,
                            ),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Row(
                                  mainAxisAlignment:
                                      MainAxisAlignment.spaceBetween,
                                  children: [
                                    Container(
                                      width: 32,
                                      height: 32,
                                      decoration: BoxDecoration(
                                        color: colors.violetBg,
                                        borderRadius: BorderRadius.circular(10),
                                      ),
                                      child: Icon(
                                        Icons.donut_large_rounded,
                                        size: 17,
                                        color: colors.violet,
                                      ),
                                    ),
                                    const SizedBox(width: 10),
                                    Expanded(
                                      child: Text(
                                        'Top categories',
                                        style: TextStyle(
                                          color: colors.textPrimary,
                                          fontSize: 15.5,
                                          fontWeight: FontWeight.w700,
                                        ),
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                      ),
                                    ),
                                    IconButton(
                                      tooltip: 'See activity',
                                      color: colors.primarySoft,
                                      icon: const Icon(
                                        Icons.arrow_forward_rounded,
                                        size: 20,
                                      ),
                                      onPressed: () =>
                                          widget.onNavigateTab?.call(1),
                                    ),
                                  ],
                                ),
                                const SizedBox(height: 14),
                                CategorySpendBreakdown(
                                  categories: summary?.byCategory ?? [],
                                  isSourceUsd: summary?.isSourceUsd ?? false,
                                ),
                              ],
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
              ),
            ),
    );
  }
}
