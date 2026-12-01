import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:fraudlens/services/notification_listener_service.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../config/app_theme.dart';
import '../../models/card.dart';
import '../../providers/auth_provider.dart';
import '../../providers/card_provider.dart';
import '../../providers/currency_provider.dart';
import '../../providers/dashboard_provider.dart';
import '../../services/api_client.dart';
import '../../widgets/date_range_filter_section.dart';
import '../../widgets/error_view.dart';
import '../../widgets/loading_indicator.dart';
import '../../widgets/spend_chart.dart';
import '../cards/link_account_screen.dart';
import '../profile/profile_screen.dart';
import '../transactions/create_transaction_screen.dart';

class DashboardScreen extends StatefulWidget {
  final Function(int tabIndex)? onNavigateTab;

  const DashboardScreen({super.key, this.onNavigateTab});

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
      context.read<CardProvider>().loadCards();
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
        ? 'Enable UPI notification access and Bank SMS access so FraudLens scores payments automatically.'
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
                    backgroundColor: colors.coral,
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

  void _showFilterModal() {
    final colors = AppColors.of(context);
    final dashProvider = context.read<DashboardProvider>();
    final cardProvider = context.read<CardProvider>();
    CardModel? tempCard = dashProvider.selectedCard;
    final dateFromController = TextEditingController(
      text: dashProvider.dateFrom ?? '',
    );
    final dateToController = TextEditingController(
      text: dashProvider.dateTo ?? '',
    );

    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (ctx) => StatefulBuilder(
        builder: (context, setModalState) {
          return Container(
            padding: EdgeInsets.only(
              left: 20,
              right: 20,
              top: 14,
              bottom: MediaQuery.of(ctx).viewInsets.bottom + 24,
            ),
            decoration: BoxDecoration(
              color: colors.surface,
              borderRadius: const BorderRadius.vertical(
                top: Radius.circular(24),
              ),
              border: Border.all(color: colors.border),
            ),
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Center(
                    child: Container(
                      width: 38,
                      height: 4,
                      margin: const EdgeInsets.only(bottom: 12),
                      decoration: BoxDecoration(
                        color: colors.border,
                        borderRadius: BorderRadius.circular(2),
                      ),
                    ),
                  ),
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Text(
                          'Filter Overview',
                          style: TextStyle(
                            color: colors.textPrimary,
                            fontSize: 17,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                      IconButton(
                        icon: Icon(
                          Icons.close,
                          size: 20,
                          color: colors.textSecondary,
                        ),
                        onPressed: () => Navigator.pop(ctx),
                      ),
                    ],
                  ),
                  const SizedBox(height: 14),

                  DropdownButtonFormField<CardModel?>(
                    isExpanded: true,
                    initialValue: tempCard,
                    decoration: const InputDecoration(
                      labelText: 'Account / Card',
                      prefixIcon: Icon(
                        Icons.account_balance_wallet_outlined,
                        size: 20,
                      ),
                    ),
                    items: [
                      const DropdownMenuItem<CardModel?>(
                        value: null,
                        child: Text(
                          'All Accounts',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      ...cardProvider.cards.map(
                        (c) => DropdownMenuItem<CardModel?>(
                          value: c,
                          child: Text(c.label, overflow: TextOverflow.ellipsis),
                        ),
                      ),
                    ],
                    onChanged: (val) => setModalState(() => tempCard = val),
                  ),
                  const SizedBox(height: 16),

                  Text(
                    'Date Range',
                    style: TextStyle(
                      color: colors.textSecondary,
                      fontSize: 12.5,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  const SizedBox(height: 8),
                  DateRangeFilterSection(
                    dateFromController: dateFromController,
                    dateToController: dateToController,
                    onChanged: () => setModalState(() {}),
                  ),
                  const SizedBox(height: 20),

                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton(
                          onPressed: () {
                            dashProvider.clearFilters();
                            Navigator.pop(ctx);
                          },
                          child: const Text('Reset'),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: ElevatedButton(
                          onPressed: () {
                            dashProvider.setCardFilter(tempCard);
                            dashProvider.setDateRange(
                              dateFromController.text.trim().isEmpty
                                  ? null
                                  : dateFromController.text.trim(),
                              dateToController.text.trim().isEmpty
                                  ? null
                                  : dateToController.text.trim(),
                            );
                            Navigator.pop(ctx);
                          },
                          child: const Text('Apply'),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Widget _buildHeroStatPill({
    required String label,
    required String value,
    required IconData icon,
    VoidCallback? onTap,
  }) {
    return Expanded(
      child: Material(
        color: Colors.white.withValues(alpha: 0.16),
        borderRadius: BorderRadius.circular(14),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(14),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 10),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Row(
                  children: [
                    Icon(icon, size: 14, color: Colors.white),
                    const Spacer(),
                    FittedBox(
                      fit: BoxFit.scaleDown,
                      alignment: Alignment.centerRight,
                      child: Text(
                        value,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                          fontFeatures: AppTheme.tabularFigures,
                        ),
                        maxLines: 1,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  label,
                  style: TextStyle(
                    color: Colors.white.withValues(alpha: 0.88),
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildQuickActionTile({
    required AppColors colors,
    required IconData icon,
    required String label,
    required Color accentColor,
    required Color accentBg,
    required VoidCallback onTap,
  }) {
    return Expanded(
      child: Material(
        color: colors.surface,
        borderRadius: BorderRadius.circular(16),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(16),
          child: Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 12),
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(16),
              border: Border.all(
                color: accentColor.withValues(alpha: colors.isDark ? 0.28 : 0.2),
              ),
              boxShadow: colors.cardShadow,
            ),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    color: accentBg,
                    borderRadius: BorderRadius.circular(11),
                  ),
                  child: Icon(icon, size: 18, color: accentColor),
                ),
                const SizedBox(height: 8),
                Text(
                  label,
                  style: TextStyle(
                    color: colors.textPrimary,
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  textAlign: TextAlign.center,
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Widget _buildCategoryProportionBar(DashboardProvider dashProvider) {
    final cats = dashProvider.summary?.byCategory ?? [];
    if (cats.isEmpty) return const SizedBox.shrink();

    final top = cats.where((c) => c.total > 0).take(5).toList();
    if (top.isEmpty) return const SizedBox.shrink();

    final sumTop = top.fold<double>(0, (acc, c) => acc + c.total);
    if (sumTop <= 0) return const SizedBox.shrink();

    const barTints = [
      Color(0xFFFFFFFF),
      Color(0xFFFDE68A),
      Color(0xFFA7F3D0),
      Color(0xFFFECDD3),
      Color(0xFFBAE6FD),
    ];

    return Padding(
      padding: const EdgeInsets.only(top: 14),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(6),
        child: SizedBox(
          height: 6,
          child: Row(
            children: [
              for (int i = 0; i < top.length; i++) ...[
                if (i > 0) const SizedBox(width: 2.5),
                Expanded(
                  flex: ((top[i].total / sumTop) * 1000).round().clamp(
                    25,
                    1000,
                  ),
                  child: Container(color: barTints[i % barTints.length]),
                ),
              ],
            ],
          ),
        ),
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

    final countFormat = NumberFormat.decimalPattern();
    final openAlerts = summary?.alertsByStatus.open ?? 0;
    final inReviewAlerts = summary?.alertsByStatus.inReview ?? 0;
    final resolvedAlerts = summary?.alertsByStatus.resolved ?? 0;
    final txnCount = summary?.transactionCount ?? 0;

    final userInitial = (user?.username.isNotEmpty == true)
        ? user!.username.substring(0, 1).toUpperCase()
        : 'U';

    final heroColors = openAlerts > 0
        ? colors.alertHeroGradient
        : colors.safeHeroGradient;

    return Scaffold(
      backgroundColor: colors.background,
      appBar: AppBar(
        title: Row(
          children: [
            Container(
              width: 30,
              height: 30,
              decoration: BoxDecoration(
                gradient: LinearGradient(colors: colors.safeHeroGradient),
                borderRadius: BorderRadius.circular(9),
              ),
              child: const Icon(
                Icons.shield_rounded,
                size: 16,
                color: Colors.white,
              ),
            ),
            const SizedBox(width: 10),
            Flexible(
              child: Text(
                user?.username.isNotEmpty == true
                    ? 'Hi, ${user!.username}'
                    : 'FraudLens',
                overflow: TextOverflow.ellipsis,
                maxLines: 1,
              ),
            ),
          ],
        ),
        actions: [
          IconButton(
            icon: Badge(
              isLabelVisible: dashProvider.hasActiveFilters,
              backgroundColor: colors.coral,
              child: const Icon(Icons.tune_rounded),
            ),
            tooltip: 'Filter',
            onPressed: _showFilterModal,
          ),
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
                              color: colors.coral,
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
      body: dashProvider.isLoading && summary == null
          ? const FintechLoadingIndicator(label: 'Loading overview...')
          : dashProvider.errorMessage != null && summary == null
          ? ErrorView(
              message: dashProvider.errorMessage!,
              onRetry: () => dashProvider.loadSummary(),
            )
          : RefreshIndicator(
              onRefresh: () => dashProvider.loadSummary(),
              color: colors.primarySoft,
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 720),
                  child: SingleChildScrollView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 96),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        // Active Filter Strip
                        if (dashProvider.hasActiveFilters) ...[
                          Container(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 12,
                              vertical: 8,
                            ),
                            margin: const EdgeInsets.only(bottom: 12),
                            decoration: BoxDecoration(
                              color: colors.surface,
                              borderRadius: BorderRadius.circular(12),
                              border: Border.all(
                                color: colors.primarySoft.withValues(alpha: 0.35),
                              ),
                            ),
                            child: Row(
                              children: [
                                Icon(
                                  Icons.filter_alt_rounded,
                                  size: 16,
                                  color: colors.primarySoft,
                                ),
                                const SizedBox(width: 8),
                                Expanded(
                                  child: Text(
                                    'Filtered: '
                                    '${dashProvider.selectedCard != null ? dashProvider.selectedCard!.label : "All accounts"}'
                                    '${dashProvider.dateFrom != null ? " · from ${dashProvider.dateFrom}" : ""}'
                                    '${dashProvider.dateTo != null ? " · to ${dashProvider.dateTo}" : ""}',
                                    style: TextStyle(
                                      fontSize: 12,
                                      color: colors.textSecondary,
                                      fontWeight: FontWeight.w600,
                                    ),
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                  ),
                                ),
                                IconButton(
                                  onPressed: () => dashProvider.clearFilters(),
                                  icon: Icon(
                                    Icons.close_rounded,
                                    size: 16,
                                    color: colors.textMuted,
                                  ),
                                  padding: EdgeInsets.zero,
                                  constraints: const BoxConstraints(
                                    minWidth: 28,
                                    minHeight: 28,
                                  ),
                                  tooltip: 'Clear filters',
                                ),
                              ],
                            ),
                          ),
                        ],

                        // Auto-Capture Onboarding Banner (Android, until both permissions granted or dismissed)
                        if (!kIsWeb &&
                            defaultTargetPlatform == TargetPlatform.android &&
                            !_hideAutoCaptureBanner &&
                            (!_notifGranted || !_smsGranted)) ...[
                          _buildAutoCaptureBanner(context),
                          const SizedBox(height: 14),
                        ],

                        // Warm Gradient Protection & Spending Hero Card
                        Container(
                          padding: const EdgeInsets.all(20),
                          decoration: BoxDecoration(
                            gradient: LinearGradient(
                              begin: Alignment.topLeft,
                              end: Alignment.bottomRight,
                              colors: heroColors,
                            ),
                            borderRadius: BorderRadius.circular(24),
                            boxShadow: [
                              BoxShadow(
                                color: heroColors.first.withValues(
                                  alpha: colors.isDark ? 0.32 : 0.28,
                                ),
                                blurRadius: 18,
                                offset: const Offset(0, 8),
                              ),
                            ],
                          ),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              // Status Pill + Currency Badge
                              Row(
                                children: [
                                  Flexible(
                                    child: InkWell(
                                      onTap: openAlerts > 0
                                          ? () => widget.onNavigateTab?.call(2)
                                          : null,
                                      borderRadius: BorderRadius.circular(20),
                                      child: Container(
                                        padding: const EdgeInsets.symmetric(
                                          horizontal: 10,
                                          vertical: 5,
                                        ),
                                        decoration: BoxDecoration(
                                          color: Colors.white.withValues(
                                            alpha: 0.2,
                                          ),
                                          borderRadius: BorderRadius.circular(
                                            20,
                                          ),
                                        ),
                                        child: Row(
                                          mainAxisSize: MainAxisSize.min,
                                          children: [
                                            Icon(
                                              openAlerts > 0
                                                  ? Icons.priority_high_rounded
                                                  : Icons.verified_user_rounded,
                                              size: 14,
                                              color: Colors.white,
                                            ),
                                            const SizedBox(width: 5),
                                            Flexible(
                                              child: Text(
                                                openAlerts > 0
                                                    ? '$openAlerts ${openAlerts == 1 ? 'payment needs' : 'payments need'} review'
                                                    : 'Protection Active',
                                                style: const TextStyle(
                                                  color: Colors.white,
                                                  fontSize: 11.5,
                                                  fontWeight: FontWeight.w700,
                                                ),
                                                maxLines: 1,
                                                overflow: TextOverflow.ellipsis,
                                              ),
                                            ),
                                            if (openAlerts > 0) ...[
                                              const SizedBox(width: 3),
                                              const Icon(
                                                Icons.chevron_right_rounded,
                                                size: 15,
                                                color: Colors.white,
                                              ),
                                            ],
                                          ],
                                        ),
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 8),
                                  Container(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 9,
                                      vertical: 4,
                                    ),
                                    decoration: BoxDecoration(
                                      color: Colors.white.withValues(
                                        alpha: 0.2,
                                      ),
                                      borderRadius: BorderRadius.circular(12),
                                    ),
                                    child: Text(
                                      currencyProvider.activeCurrency,
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontSize: 11,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 16),
                              Text(
                                'Total spending',
                                style: TextStyle(
                                  color: Colors.white.withValues(alpha: 0.85),
                                  fontSize: 12.5,
                                  fontWeight: FontWeight.w600,
                                ),
                              ),
                              const SizedBox(height: 4),
                              FittedBox(
                                fit: BoxFit.scaleDown,
                                alignment: Alignment.centerLeft,
                                child: Text(
                                  currencyProvider.format(
                                    summary?.totalSpend ?? 0,
                                    isSourceUsd: summary?.isSourceUsd ?? false,
                                  ),
                                  style: const TextStyle(
                                    color: Colors.white,
                                    fontSize: 32,
                                    fontWeight: FontWeight.w800,
                                    letterSpacing: -0.9,
                                    fontFeatures: AppTheme.tabularFigures,
                                  ),
                                  maxLines: 1,
                                ),
                              ),
                              if ((summary?.isSourceUsd ?? false) &&
                                  currencyProvider.isConvertedFromUsd) ...[
                                const SizedBox(height: 3),
                                Text(
                                  'Converted from \$${NumberFormat.compact().format(summary?.totalSpend ?? 0)} USD base',
                                  style: TextStyle(
                                    color: Colors.white.withValues(alpha: 0.82),
                                    fontSize: 11.5,
                                  ),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ],
                              _buildCategoryProportionBar(dashProvider),
                              const SizedBox(height: 14),
                              Row(
                                children: [
                                  _buildHeroStatPill(
                                    label: 'Transactions',
                                    value: countFormat.format(txnCount),
                                    icon: Icons.swap_horiz_rounded,
                                    onTap: () => widget.onNavigateTab?.call(1),
                                  ),
                                  const SizedBox(width: 8),
                                  _buildHeroStatPill(
                                    label: 'In review',
                                    value: countFormat.format(inReviewAlerts),
                                    icon: Icons.schedule_rounded,
                                    onTap: () => widget.onNavigateTab?.call(2),
                                  ),
                                  const SizedBox(width: 8),
                                  _buildHeroStatPill(
                                    label: 'Resolved',
                                    value: countFormat.format(resolvedAlerts),
                                    icon: Icons.check_circle_outline_rounded,
                                    onTap: () => widget.onNavigateTab?.call(2),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),

                        const SizedBox(height: 14),

                        // Playful Quick Actions Row
                        Row(
                          children: [
                            _buildQuickActionTile(
                              colors: colors,
                              icon: Icons.add_moderator_rounded,
                              label: 'Check Payment',
                              accentColor: colors.coral,
                              accentBg: colors.coralBg,
                              onTap: () {
                                Navigator.push(
                                  context,
                                  MaterialPageRoute(
                                    builder: (_) =>
                                        const CreateTransactionScreen(),
                                  ),
                                );
                              },
                            ),
                            const SizedBox(width: 10),
                            _buildQuickActionTile(
                              colors: colors,
                              icon: Icons.account_balance_rounded,
                              label: 'Link Bank',
                              accentColor: colors.primarySoft,
                              accentBg: colors.primaryBg,
                              onTap: () {
                                Navigator.push(
                                  context,
                                  MaterialPageRoute(
                                    builder: (_) => const LinkAccountScreen(),
                                  ),
                                );
                              },
                            ),
                            const SizedBox(width: 10),
                            _buildQuickActionTile(
                              colors: colors,
                              icon: Icons.shield_outlined,
                              label: openAlerts > 0
                                  ? '$openAlerts Alerts'
                                  : 'Alerts',
                              accentColor: openAlerts > 0
                                  ? colors.riskCritical
                                  : colors.violet,
                              accentBg: openAlerts > 0
                                  ? colors.riskCriticalBg
                                  : colors.violetBg,
                              onTap: () => widget.onNavigateTab?.call(2),
                            ),
                          ],
                        ),

                        const SizedBox(height: 16),

                        // Spending Over Time Chart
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
                                children: [
                                  Container(
                                    width: 32,
                                    height: 32,
                                    decoration: BoxDecoration(
                                      color: colors.coralBg,
                                      borderRadius: BorderRadius.circular(10),
                                    ),
                                    child: Icon(
                                      Icons.show_chart_rounded,
                                      size: 17,
                                      color: colors.coral,
                                    ),
                                  ),
                                  const SizedBox(width: 10),
                                  Expanded(
                                    child: Text(
                                      'Spending over time',
                                      style: TextStyle(
                                        color: colors.textPrimary,
                                        fontSize: 15.5,
                                        fontWeight: FontWeight.w700,
                                      ),
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ),
                                  const SizedBox(width: 8),
                                  Container(
                                    padding: const EdgeInsets.symmetric(
                                      horizontal: 9,
                                      vertical: 4,
                                    ),
                                    decoration: BoxDecoration(
                                      color: colors.surfaceMuted,
                                      borderRadius: BorderRadius.circular(10),
                                    ),
                                    child: Text(
                                      currencyProvider.activeCurrency,
                                      style: TextStyle(
                                        color: colors.textSecondary,
                                        fontSize: 11,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                              const SizedBox(height: 18),
                              MonthlySpendChart(
                                monthlyData: summary?.monthly ?? [],
                                isSourceUsd: summary?.isSourceUsd ?? false,
                              ),
                            ],
                          ),
                        ),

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
                                  TextButton(
                                    onPressed: () =>
                                        widget.onNavigateTab?.call(1),
                                    style: TextButton.styleFrom(
                                      foregroundColor: colors.primarySoft,
                                      padding: const EdgeInsets.symmetric(
                                        horizontal: 8,
                                      ),
                                      minimumSize: const Size(0, 32),
                                      tapTargetSize:
                                          MaterialTapTargetSize.shrinkWrap,
                                    ),
                                    child: const Text(
                                      'See activity',
                                      style: TextStyle(
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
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
                    ),
                  ),
                ),
              ),
            ),
    );
  }
}
