import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../config/app_theme.dart';
import '../../widgets/home_button.dart';
import '../../providers/alert_provider.dart';
import '../../providers/card_provider.dart';
import '../../providers/currency_provider.dart';
import '../../providers/investigation_provider.dart';
import '../../widgets/empty_state.dart';
import '../../widgets/error_view.dart';
import '../../widgets/loading_indicator.dart';
import '../../widgets/pagination_bar.dart';
import '../../widgets/risk_badge.dart';
import '../investigations/investigations_list_screen.dart';
import 'alert_detail_screen.dart';

class AlertsListScreen extends StatefulWidget {
  final VoidCallback? onHome;
  const AlertsListScreen({super.key, this.onHome});

  @override
  State<AlertsListScreen> createState() => _AlertsListScreenState();
}

class _AlertsListScreenState extends State<AlertsListScreen> {
  int _selectedSection = 0; // 0 = Alerts, 1 = Review History

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final alertProvider = context.read<AlertProvider>();
      if (alertProvider.alerts.isEmpty) {
        alertProvider.loadAlerts();
      }
      context.read<CardProvider>().loadCards();
    });
  }

  void _showFilterModal() {
    final colors = AppColors.of(context);
    final alertProvider = context.read<AlertProvider>();
    final cardProvider = context.read<CardProvider>();

    int? tempCardId = alertProvider.cardId;
    double? tempMinScore = alertProvider.minScore;
    String? tempOrdering = alertProvider.ordering;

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
                          'Filter Alerts',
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

                  DropdownButtonFormField<int?>(
                    isExpanded: true,
                    initialValue: tempCardId,
                    decoration: const InputDecoration(
                      labelText: 'Account / Card',
                      prefixIcon: Icon(
                        Icons.account_balance_wallet_outlined,
                        size: 20,
                      ),
                    ),
                    items: [
                      const DropdownMenuItem<int?>(
                        value: null,
                        child: Text(
                          'All Accounts',
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      ...cardProvider.cards.map(
                        (c) => DropdownMenuItem<int?>(
                          value: c.id,
                          child: Text(c.label, overflow: TextOverflow.ellipsis),
                        ),
                      ),
                    ],
                    onChanged: (val) => setModalState(() => tempCardId = val),
                  ),
                  const SizedBox(height: 14),

                  DropdownButtonFormField<double?>(
                    isExpanded: true,
                    initialValue: tempMinScore,
                    decoration: const InputDecoration(
                      labelText: 'Minimum Risk Score',
                      prefixIcon: Icon(Icons.speed_outlined, size: 20),
                    ),
                    items: const [
                      DropdownMenuItem(value: null, child: Text('All scores')),
                      DropdownMenuItem(
                        value: 0.50,
                        child: Text('50% or higher'),
                      ),
                      DropdownMenuItem(
                        value: 0.65,
                        child: Text('65% or higher'),
                      ),
                      DropdownMenuItem(
                        value: 0.80,
                        child: Text('80% or higher (Critical)'),
                      ),
                      DropdownMenuItem(
                        value: 0.90,
                        child: Text('90% or higher'),
                      ),
                    ],
                    onChanged: (val) => setModalState(() => tempMinScore = val),
                  ),
                  const SizedBox(height: 14),

                  DropdownButtonFormField<String?>(
                    isExpanded: true,
                    initialValue: tempOrdering,
                    decoration: const InputDecoration(
                      labelText: 'Sort Order',
                      prefixIcon: Icon(Icons.sort_rounded, size: 20),
                    ),
                    items: const [
                      DropdownMenuItem(
                        value: '-created_at',
                        child: Text('Newest first'),
                      ),
                      DropdownMenuItem(
                        value: '-score',
                        child: Text('Highest risk first'),
                      ),
                      DropdownMenuItem(
                        value: 'created_at',
                        child: Text('Oldest first'),
                      ),
                    ],
                    onChanged: (val) => setModalState(() => tempOrdering = val),
                  ),
                  const SizedBox(height: 20),

                  Row(
                    children: [
                      Expanded(
                        child: OutlinedButton(
                          onPressed: () {
                            alertProvider.resetFilters();
                            Navigator.pop(ctx);
                          },
                          child: const Text('Reset'),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: ElevatedButton(
                          onPressed: () {
                            alertProvider.setCard(tempCardId);
                            alertProvider.setMinScore(tempMinScore);
                            alertProvider.setOrdering(
                              tempOrdering ?? '-created_at',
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

  Widget _buildSectionTab({
    required AppColors colors,
    required String label,
    required int index,
    required Color accent,
  }) {
    final selected = _selectedSection == index;
    return Expanded(
      child: GestureDetector(
        onTap: () => setState(() => _selectedSection = index),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 180),
          padding: const EdgeInsets.symmetric(vertical: 10),
          decoration: BoxDecoration(
            color: selected ? colors.surface : Colors.transparent,
            borderRadius: BorderRadius.circular(11),
            border: selected
                ? Border.all(color: accent.withValues(alpha: 0.35))
                : null,
            boxShadow: selected ? colors.cardShadow : const [],
          ),
          alignment: Alignment.center,
          child: Text(
            label,
            style: TextStyle(
              color: selected ? accent : colors.textMuted,
              fontSize: 13,
              fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
            ),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final alertProvider = context.watch<AlertProvider>();
    final currencyProvider = context.watch<CurrencyProvider>();
    final dateFormat = DateFormat('MMM d, yyyy · h:mm a');
    final activeStatus = alertProvider.statusFilter;
    final totalPages = (alertProvider.count / 50).ceil();

    return Scaffold(
      backgroundColor: colors.background,
      appBar: AppBar(
        leading: widget.onHome == null ? null : const BackButton(),
        titleSpacing: widget.onHome == null ? null : 0,
        title: const FittedBox(fit: BoxFit.scaleDown, child: Text('Alerts')),
        actions: [
          if (widget.onHome != null)
            FraudLensHomeButton(onPressed: widget.onHome!),
          if (_selectedSection == 0)
            IconButton(
              icon: Badge(
                isLabelVisible: alertProvider.hasActiveFilters,
                backgroundColor: colors.coral,
                child: const Icon(Icons.tune_rounded),
              ),
              tooltip: 'Filter',
              onPressed: _showFilterModal,
            ),
          IconButton(
            icon: const Icon(Icons.refresh_rounded),
            tooltip: 'Refresh',
            onPressed: () {
              if (_selectedSection == 0) {
                alertProvider.loadAlerts(page: alertProvider.page);
              } else {
                final invProvider = context.read<InvestigationProvider>();
                invProvider.loadInvestigations(page: invProvider.page);
              }
            },
          ),
        ],
      ),
      body: Column(
        children: [
          // Top Mode Switcher: Active Alerts vs Past History
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 10),
            child: Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 720),
                child: Container(
                  padding: const EdgeInsets.all(4),
                  decoration: BoxDecoration(
                    color: colors.surfaceMuted,
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Row(
                    children: [
                      _buildSectionTab(
                        colors: colors,
                        label: 'Alerts',
                        index: 0,
                        accent: colors.coral,
                      ),
                      _buildSectionTab(
                        colors: colors,
                        label: 'History',
                        index: 1,
                        accent: colors.primarySoft,
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),

          if (_selectedSection == 1)
            const Expanded(child: InvestigationsFeedView())
          else ...[
            // Status Filter Strip
            Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 720),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: SingleChildScrollView(
                    scrollDirection: Axis.horizontal,
                    child: Row(
                      children: [
                        _StatusFilterChip(
                          label: 'All',
                          isSelected:
                              activeStatus == null || activeStatus.isEmpty,
                          color: colors.bronze,
                          onTap: () => alertProvider.setStatus(null),
                        ),
                        const SizedBox(width: 8),
                        _StatusFilterChip(
                          label: 'Open',
                          isSelected: activeStatus == 'open',
                          color: colors.riskCritical,
                          onTap: () => alertProvider.setStatus('open'),
                        ),
                        const SizedBox(width: 8),
                        _StatusFilterChip(
                          label: 'In Review',
                          isSelected: activeStatus == 'in_review',
                          color: colors.amber,
                          onTap: () => alertProvider.setStatus('in_review'),
                        ),
                        const SizedBox(width: 8),
                        _StatusFilterChip(
                          label: 'Resolved',
                          isSelected: activeStatus == 'resolved',
                          color: colors.emerald,
                          onTap: () => alertProvider.setStatus('resolved'),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),

            Center(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 720),
                child: Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 16,
                    vertical: 8,
                  ),
                  child: Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Expanded(
                        child: Text(
                          '${NumberFormat.decimalPattern().format(alertProvider.count)} ${alertProvider.count == 1 ? 'alert' : 'alerts'}',
                          style: TextStyle(
                            fontSize: 12,
                            color: colors.textMuted,
                            fontWeight: FontWeight.w600,
                            fontFeatures: AppTheme.tabularFigures,
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      if (totalPages > 1)
                        Text(
                          'Page ${alertProvider.page} of $totalPages',
                          style: TextStyle(
                            fontSize: 12,
                            color: colors.textMuted,
                            fontWeight: FontWeight.w600,
                            fontFeatures: AppTheme.tabularFigures,
                          ),
                        ),
                    ],
                  ),
                ),
              ),
            ),

            Expanded(
              child: alertProvider.isLoading && alertProvider.alerts.isEmpty
                  ? const FintechLoadingIndicator(label: 'Loading alerts...')
                  : alertProvider.errorMessage != null &&
                        alertProvider.alerts.isEmpty
                  ? ErrorView(
                      message: alertProvider.errorMessage!,
                      onRetry: () => alertProvider.loadAlerts(),
                    )
                  : alertProvider.alerts.isEmpty
                  ? EmptyStateView(
                      icon: Icons.verified_user_outlined,
                      title: alertProvider.hasActiveFilters
                          ? 'No matching alerts'
                          : 'No alerts yet',
                      message: alertProvider.hasActiveFilters
                          ? 'No alerts match your current filters.'
                          : 'When a payment is flagged, you can review the reasons and record a decision here.',
                      accentColor: colors.emerald,
                      actionLabel: alertProvider.hasActiveFilters
                          ? 'Clear filters'
                          : null,
                      onAction: alertProvider.hasActiveFilters
                          ? () => alertProvider.resetFilters()
                          : null,
                    )
                  : RefreshIndicator(
                      onRefresh: () =>
                          alertProvider.loadAlerts(page: alertProvider.page),
                      color: colors.primarySoft,
                      child: Center(
                        child: ConstrainedBox(
                          constraints: const BoxConstraints(maxWidth: 720),
                          child: ListView.separated(
                            physics: const AlwaysScrollableScrollPhysics(),
                            padding: const EdgeInsets.fromLTRB(16, 4, 16, 96),
                            itemCount:
                                alertProvider.alerts.length +
                                (totalPages > 1 ? 1 : 0),
                            separatorBuilder: (_, _) =>
                                const SizedBox(height: 12),
                            itemBuilder: (context, index) {
                              if (index == alertProvider.alerts.length) {
                                return InlinePaginationBar(
                                  currentPage: alertProvider.page,
                                  totalPages: totalPages,
                                  hasPrevious: alertProvider.hasPrevious,
                                  hasNext: alertProvider.hasNext,
                                  isLoading: alertProvider.isLoading,
                                  onPrevious: () =>
                                      alertProvider.previousPage(),
                                  onNext: () => alertProvider.nextPage(),
                                );
                              }

                              final alert = alertProvider.alerts[index];
                              final txn = alert.transaction;
                              final topReason = alert.reasons.isNotEmpty
                                  ? alert.reasons.first
                                  : null;
                              final amountText = currencyProvider.format(
                                txn?.amount ?? 0,
                                isSourceUsd: txn?.isSourceUsd ?? true,
                              );
                              final statusAccent = alert.status == 'open'
                                  ? colors.riskCritical
                                  : (alert.status == 'in_review'
                                        ? colors.amber
                                        : colors.emerald);
                              final statusBg = alert.status == 'open'
                                  ? colors.riskCriticalBg
                                  : (alert.status == 'in_review'
                                        ? colors.amberBg
                                        : colors.riskLowBg);

                              return Container(
                                decoration: BoxDecoration(
                                  color: colors.surface,
                                  borderRadius: BorderRadius.circular(18),
                                  border: Border.all(
                                    color: alert.status == 'open'
                                        ? colors.riskCritical.withValues(
                                            alpha: 0.34,
                                          )
                                        : colors.border,
                                  ),
                                  boxShadow: colors.cardShadow,
                                ),
                                clipBehavior: Clip.antiAlias,
                                child: Material(
                                  color: Colors.transparent,
                                  child: InkWell(
                                    onTap: () {
                                      Navigator.push(
                                        context,
                                        MaterialPageRoute(
                                          builder: (_) =>
                                              AlertDetailScreen(alert: alert),
                                        ),
                                      );
                                    },
                                    child: Container(
                                      decoration: BoxDecoration(
                                        border: Border(
                                          left: BorderSide(
                                            color: statusAccent,
                                            width: 4,
                                          ),
                                        ),
                                      ),
                                      padding: const EdgeInsets.all(15),
                                      child: Column(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.start,
                                        children: [
                                          SizedBox(
                                            width: double.infinity,
                                            child: Wrap(
                                              alignment:
                                                  WrapAlignment.spaceBetween,
                                              crossAxisAlignment:
                                                  WrapCrossAlignment.center,
                                              spacing: 8,
                                              runSpacing: 6,
                                              children: [
                                                RiskScoreBadge(
                                                  score: alert.score,
                                                  threshold: alert.threshold,
                                                ),
                                                Wrap(
                                                  spacing: 6,
                                                  runSpacing: 4,
                                                  children: [
                                                    AlertStatusBadge(
                                                      status: alert.status,
                                                    ),
                                                    if (alert.latestVerdict !=
                                                        null)
                                                      VerdictBadge(
                                                        verdict: alert
                                                            .latestVerdict!,
                                                      ),
                                                  ],
                                                ),
                                              ],
                                            ),
                                          ),
                                          const SizedBox(height: 12),

                                          // Merchant & Amount
                                          Row(
                                            crossAxisAlignment:
                                                CrossAxisAlignment.center,
                                            children: [
                                              Container(
                                                width: 40,
                                                height: 40,
                                                decoration: BoxDecoration(
                                                  color: statusBg,
                                                  borderRadius:
                                                      BorderRadius.circular(13),
                                                ),
                                                child: Icon(
                                                  alert.status == 'open'
                                                      ? Icons.gpp_maybe_rounded
                                                      : (alert.status ==
                                                                'in_review'
                                                            ? Icons
                                                                  .schedule_rounded
                                                            : Icons
                                                                  .verified_user_rounded),
                                                  size: 20,
                                                  color: statusAccent,
                                                ),
                                              ),
                                              const SizedBox(width: 11),
                                              Expanded(
                                                child: Column(
                                                  crossAxisAlignment:
                                                      CrossAxisAlignment.start,
                                                  children: [
                                                    Text(
                                                      txn?.merchant ??
                                                          'Unknown Merchant',
                                                      style: TextStyle(
                                                        color:
                                                            colors.textPrimary,
                                                        fontSize: 15,
                                                        fontWeight:
                                                            FontWeight.w700,
                                                      ),
                                                      maxLines: 1,
                                                      overflow:
                                                          TextOverflow.ellipsis,
                                                    ),
                                                    const SizedBox(height: 3),
                                                    Text(
                                                      txn != null
                                                          ? dateFormat.format(
                                                              txn.occurredAt,
                                                            )
                                                          : '',
                                                      style: TextStyle(
                                                        color: colors.textMuted,
                                                        fontSize: 12,
                                                      ),
                                                      maxLines: 1,
                                                      overflow:
                                                          TextOverflow.ellipsis,
                                                    ),
                                                  ],
                                                ),
                                              ),
                                              const SizedBox(width: 10),
                                              ConstrainedBox(
                                                constraints:
                                                    const BoxConstraints(
                                                      maxWidth: 118,
                                                    ),
                                                child: FittedBox(
                                                  fit: BoxFit.scaleDown,
                                                  alignment:
                                                      Alignment.centerRight,
                                                  child: Text(
                                                    amountText,
                                                    style: TextStyle(
                                                      color: colors.textPrimary,
                                                      fontSize: 15.5,
                                                      fontWeight:
                                                          FontWeight.w800,
                                                      fontFeatures: AppTheme
                                                          .tabularFigures,
                                                    ),
                                                    maxLines: 1,
                                                  ),
                                                ),
                                              ),
                                            ],
                                          ),

                                          if (topReason != null) ...[
                                            const SizedBox(height: 11),
                                            Container(
                                              width: double.infinity,
                                              padding:
                                                  const EdgeInsets.symmetric(
                                                    horizontal: 11,
                                                    vertical: 8,
                                                  ),
                                              decoration: BoxDecoration(
                                                color: alert.status == 'open'
                                                    ? colors.riskCriticalBg
                                                    : colors.surfaceMuted,
                                                borderRadius:
                                                    BorderRadius.circular(11),
                                              ),
                                              child: Text(
                                                topReason.text,
                                                style: TextStyle(
                                                  color: alert.status == 'open'
                                                      ? colors.textPrimary
                                                      : colors.textSecondary,
                                                  fontSize: 12,
                                                  fontWeight: FontWeight.w500,
                                                ),
                                                maxLines: 2,
                                                overflow: TextOverflow.ellipsis,
                                              ),
                                            ),
                                          ],

                                          const SizedBox(height: 11),
                                          Row(
                                            children: [
                                              Expanded(
                                                child: Text(
                                                  txn?.cardLabel ??
                                                      'Alert #${alert.id}',
                                                  style: TextStyle(
                                                    color: colors.textMuted,
                                                    fontSize: 11.5,
                                                  ),
                                                  maxLines: 1,
                                                  overflow:
                                                      TextOverflow.ellipsis,
                                                ),
                                              ),
                                              const SizedBox(width: 8),
                                              Container(
                                                padding:
                                                    const EdgeInsets.symmetric(
                                                      horizontal: 10,
                                                      vertical: 4,
                                                    ),
                                                decoration: BoxDecoration(
                                                  color: statusBg,
                                                  borderRadius:
                                                      BorderRadius.circular(12),
                                                ),
                                                child: Row(
                                                  mainAxisSize:
                                                      MainAxisSize.min,
                                                  children: [
                                                    Text(
                                                      'Review',
                                                      style: TextStyle(
                                                        color: statusAccent,
                                                        fontSize: 12,
                                                        fontWeight:
                                                            FontWeight.w700,
                                                      ),
                                                    ),
                                                    const SizedBox(width: 2),
                                                    Icon(
                                                      Icons
                                                          .chevron_right_rounded,
                                                      size: 16,
                                                      color: statusAccent,
                                                    ),
                                                  ],
                                                ),
                                              ),
                                            ],
                                          ),
                                        ],
                                      ),
                                    ),
                                  ),
                                ),
                              );
                            },
                          ),
                        ),
                      ),
                    ),
            ),
          ],
        ],
      ),
    );
  }
}

class _StatusFilterChip extends StatelessWidget {
  final String label;
  final bool isSelected;
  final Color? color;
  final VoidCallback onTap;

  const _StatusFilterChip({
    required this.label,
    required this.isSelected,
    this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final effectiveColor = color ?? colors.textPrimary;
    final selectedFg = (color != null || !colors.isDark)
        ? Colors.white
        : const Color(0xFF171719);

    return Material(
      color: isSelected ? effectiveColor : colors.surface,
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(20),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 7.5),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(20),
            border: Border.all(
              color: isSelected ? effectiveColor : colors.border,
            ),
          ),
          child: Text(
            label,
            style: TextStyle(
              color: isSelected ? selectedFg : colors.textSecondary,
              fontSize: 12.5,
              fontWeight: FontWeight.w600,
            ),
          ),
        ),
      ),
    );
  }
}
