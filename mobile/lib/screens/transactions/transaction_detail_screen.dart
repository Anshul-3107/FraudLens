import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../config/app_theme.dart';
import '../../models/alert.dart';
import '../../models/transaction.dart';
import '../../providers/currency_provider.dart';
import '../../services/alert_service.dart';
import '../../widgets/risk_badge.dart';
import '../../widgets/shap_factor_card.dart';
import '../alerts/alert_detail_screen.dart';
import '../chat/richie_chat_sheet.dart';

class TransactionDetailScreen extends StatefulWidget {
  final TransactionModel transaction;

  const TransactionDetailScreen({super.key, required this.transaction});

  @override
  State<TransactionDetailScreen> createState() =>
      _TransactionDetailScreenState();
}

class _TransactionDetailScreenState extends State<TransactionDetailScreen> {
  AlertModel? _associatedAlert;
  bool _loadingAlert = false;

  @override
  void initState() {
    super.initState();
    if (widget.transaction.hasAlert) {
      _loadAlertDetails();
    }
  }

  Future<void> _loadAlertDetails() async {
    setState(() => _loadingAlert = true);
    try {
      final alertsResp = await AlertService().getAlerts(
        cardId: widget.transaction.card,
        page: 1,
      );
      final match = alertsResp.results.firstWhere(
        (a) => a.transaction?.id == widget.transaction.id,
        orElse: () => alertsResp.results.isNotEmpty
            ? alertsResp.results.first
            : throw Exception('Alert not found'),
      );
      if (mounted) {
        setState(() {
          _associatedAlert = match;
          _loadingAlert = false;
        });
      }
    } catch (_) {
      if (mounted) setState(() => _loadingAlert = false);
    }
  }

  String _sourceLabel(String src) {
    switch (src.toLowerCase()) {
      case 'notification':
        return 'UPI notification';
      case 'sms':
        return 'Bank SMS';
      case 'upload':
        return 'Manual entry';
      case 'aa_sandbox':
        return 'Account aggregator';
      default:
        return 'Card activity';
    }
  }

  Widget _buildDetailRow(
    BuildContext context,
    String label,
    String value, {
    Widget? trailing,
  }) {
    final colors = AppColors.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 11.5),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        mainAxisAlignment: MainAxisAlignment.spaceBetween,
        children: [
          Text(
            label,
            style: TextStyle(color: colors.textSecondary, fontSize: 13),
          ),
          const SizedBox(width: 14),
          if (trailing != null)
            Flexible(child: trailing)
          else
            Flexible(
              child: Text(
                value,
                style: TextStyle(
                  color: colors.textPrimary,
                  fontSize: 13.5,
                  fontWeight: FontWeight.w600,
                ),
                textAlign: TextAlign.end,
              ),
            ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final txn = widget.transaction;
    final currencyProvider = context.watch<CurrencyProvider>();
    final dateFormat = DateFormat('MMMM d, yyyy · h:mm a');
    final displayAmount =
        '${txn.isReceived ? '+' : ''}${currencyProvider.format(txn.amount, isSourceUsd: txn.isSourceUsd)}';

    final catColor = colors.getCategoryColor(txn.category);
    final catBg = colors.getCategoryBg(txn.category);
    final catIcon = colors.getCategoryIcon(txn.category);

    final heroAccent = txn.hasAlert
        ? colors.riskCritical
        : (txn.isReceived ? colors.riskLow : catColor);

    return Scaffold(
      backgroundColor: colors.background,
      appBar: AppBar(title: const Text('Transaction')),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 640),
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                // Warm Receipt Summary Header
                Container(
                  decoration: BoxDecoration(
                    color: colors.surface,
                    borderRadius: BorderRadius.circular(22),
                    border: Border.all(
                      color: heroAccent.withValues(alpha: 0.3),
                    ),
                    boxShadow: colors.cardShadow,
                  ),
                  clipBehavior: Clip.antiAlias,
                  child: Column(
                    children: [
                      Container(
                        height: 6,
                        decoration: BoxDecoration(
                          gradient: LinearGradient(
                            colors: txn.hasAlert
                                ? colors.alertHeroGradient
                                : (txn.isReceived
                                      ? colors.safeHeroGradient
                                      : [catColor, colors.amber]),
                          ),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 20,
                          vertical: 22,
                        ),
                        child: Column(
                          children: [
                            Container(
                              width: 58,
                              height: 58,
                              decoration: BoxDecoration(
                                color: txn.hasAlert
                                    ? colors.riskCriticalBg
                                    : (txn.isReceived
                                          ? colors.riskLowBg
                                          : catBg),
                                borderRadius: BorderRadius.circular(18),
                                border: Border.all(
                                  color: heroAccent.withValues(alpha: 0.28),
                                ),
                              ),
                              child: Icon(
                                txn.hasAlert
                                    ? Icons.priority_high_rounded
                                    : (txn.isReceived
                                          ? Icons.south_west_rounded
                                          : catIcon),
                                size: 26,
                                color: heroAccent,
                              ),
                            ),
                            const SizedBox(height: 14),
                            FittedBox(
                              fit: BoxFit.scaleDown,
                              child: Text(
                                displayAmount,
                                style: TextStyle(
                                  color: txn.hasAlert
                                      ? colors.riskCritical
                                      : (txn.isReceived
                                            ? colors.riskLow
                                            : colors.textPrimary),
                                  fontSize: 33,
                                  fontWeight: FontWeight.w800,
                                  letterSpacing: -0.9,
                                  fontFeatures: AppTheme.tabularFigures,
                                ),
                              ),
                            ),
                            if (txn.isSourceUsd &&
                                currencyProvider.isConvertedFromUsd) ...[
                              const SizedBox(height: 4),
                              Text(
                                'Original: \$${txn.amount.toStringAsFixed(2)} USD · 1 USD = ${currencyProvider.activeRateFromUsd.toStringAsFixed(2)} ${currencyProvider.activeCurrency}',
                                style: TextStyle(
                                  color: colors.textMuted,
                                  fontSize: 12,
                                ),
                                textAlign: TextAlign.center,
                              ),
                            ],
                            const SizedBox(height: 8),
                            Text(
                              txn.merchant,
                              style: TextStyle(
                                color: colors.textPrimary,
                                fontSize: 17,
                                fontWeight: FontWeight.w700,
                              ),
                              textAlign: TextAlign.center,
                            ),
                            const SizedBox(height: 4),
                            Text(
                              dateFormat.format(txn.occurredAt),
                              style: TextStyle(
                                color: colors.textMuted,
                                fontSize: 12.5,
                              ),
                              textAlign: TextAlign.center,
                            ),
                            if (txn.hasAlert) ...[
                              const SizedBox(height: 12),
                              Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 12,
                                  vertical: 6,
                                ),
                                decoration: BoxDecoration(
                                  color: colors.riskCriticalBg,
                                  borderRadius: BorderRadius.circular(20),
                                  border: Border.all(
                                    color: colors.riskCritical.withValues(
                                      alpha: 0.25,
                                    ),
                                  ),
                                ),
                                child: Wrap(
                                  crossAxisAlignment: WrapCrossAlignment.center,
                                  alignment: WrapAlignment.center,
                                  spacing: 6,
                                  children: [
                                    Icon(
                                      Icons.shield_outlined,
                                      size: 14,
                                      color: colors.riskCritical,
                                    ),
                                    Text(
                                      'Flagged for review',
                                      style: TextStyle(
                                        color: colors.riskCritical,
                                        fontSize: 12,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 14),

                // Associated Security Alert Card
                if (txn.hasAlert) ...[
                  Container(
                    padding: const EdgeInsets.all(18),
                    decoration: BoxDecoration(
                      color: colors.surface,
                      borderRadius: BorderRadius.circular(20),
                      border: Border.all(
                        color: colors.riskCritical.withValues(alpha: 0.35),
                      ),
                      boxShadow: colors.cardShadow,
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        SizedBox(
                          width: double.infinity,
                          child: Wrap(
                            alignment: WrapAlignment.spaceBetween,
                            crossAxisAlignment: WrapCrossAlignment.center,
                            spacing: 8,
                            runSpacing: 6,
                            children: [
                              Text(
                                'Security Alert',
                                style: TextStyle(
                                  color: colors.textPrimary,
                                  fontSize: 15.5,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                              if (_associatedAlert != null)
                                RiskScoreBadge(
                                  score: _associatedAlert!.score,
                                  threshold: _associatedAlert!.threshold,
                                ),
                            ],
                          ),
                        ),
                        const SizedBox(height: 12),
                        if (_loadingAlert)
                          const Padding(
                            padding: EdgeInsets.symmetric(vertical: 14),
                            child: Center(
                              child: SizedBox(
                                width: 22,
                                height: 22,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2,
                                ),
                              ),
                            ),
                          )
                        else if (_associatedAlert != null) ...[
                          Row(
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Text(
                                'Status',
                                style: TextStyle(
                                  color: colors.textSecondary,
                                  fontSize: 13,
                                ),
                              ),
                              const SizedBox(width: 8),
                              Flexible(
                                child: AlertStatusBadge(
                                  status: _associatedAlert!.status,
                                ),
                              ),
                            ],
                          ),
                          if (_associatedAlert!.reasons.isNotEmpty) ...[
                            const SizedBox(height: 14),
                            Text(
                              'Why it was flagged',
                              style: TextStyle(
                                color: colors.textPrimary,
                                fontSize: 13,
                                fontWeight: FontWeight.w700,
                              ),
                            ),
                            const SizedBox(height: 10),
                            ..._associatedAlert!.reasons
                                .take(2)
                                .map((r) => ShapFactorCard(reason: r)),
                          ],
                          const SizedBox(height: 8),
                          SizedBox(
                            width: double.infinity,
                            child: ElevatedButton(
                              onPressed: () {
                                Navigator.push(
                                  context,
                                  MaterialPageRoute(
                                    builder: (_) => AlertDetailScreen(
                                      alert: _associatedAlert!,
                                    ),
                                  ),
                                );
                              },
                              child: const Text('Review & Respond'),
                            ),
                          ),
                        ] else
                          Text(
                            'This transaction looked unusual compared to your normal activity.',
                            style: TextStyle(
                              color: colors.textSecondary,
                              fontSize: 13,
                            ),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 14),
                ],

                // Clean Receipt Details
                Container(
                  padding: const EdgeInsets.symmetric(
                    horizontal: 18,
                    vertical: 14,
                  ),
                  decoration: BoxDecoration(
                    color: colors.surface,
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: colors.border),
                    boxShadow: colors.cardShadow,
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Padding(
                        padding: const EdgeInsets.only(top: 4, bottom: 8),
                        child: Text(
                          'Details',
                          style: TextStyle(
                            color: colors.textPrimary,
                            fontSize: 15,
                            fontWeight: FontWeight.w700,
                          ),
                        ),
                      ),
                      Divider(color: colors.borderSubtle, height: 1),
                      _buildDetailRow(context, 'Account', txn.cardLabel),
                      Divider(color: colors.borderSubtle, height: 1),
                      _buildDetailRow(
                        context,
                        'Category',
                        '',
                        trailing: Container(
                          padding: const EdgeInsets.symmetric(
                            horizontal: 9,
                            vertical: 4,
                          ),
                          decoration: BoxDecoration(
                            color: catBg,
                            borderRadius: BorderRadius.circular(12),
                          ),
                          child: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Container(
                                width: 7,
                                height: 7,
                                decoration: BoxDecoration(
                                  color: catColor,
                                  shape: BoxShape.circle,
                                ),
                              ),
                              const SizedBox(width: 6),
                              Flexible(
                                child: Text(
                                  AppColors.friendlyCategoryName(txn.category),
                                  style: TextStyle(
                                    color: catColor,
                                    fontSize: 12.5,
                                    fontWeight: FontWeight.w700,
                                  ),
                                  overflow: TextOverflow.ellipsis,
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                      Divider(color: colors.borderSubtle, height: 1),
                      _buildDetailRow(
                        context,
                        'Detected via',
                        _sourceLabel(txn.source),
                      ),
                      if (txn.merchLat != null && txn.merchLong != null) ...[
                        Divider(color: colors.borderSubtle, height: 1),
                        _buildDetailRow(
                          context,
                          'Location',
                          '${txn.merchLat!.toStringAsFixed(3)}, ${txn.merchLong!.toStringAsFixed(3)}',
                        ),
                      ],
                      Divider(color: colors.borderSubtle, height: 1),
                      _buildDetailRow(
                        context,
                        'Reference',
                        txn.transRef.isNotEmpty ? txn.transRef : '—',
                      ),
                      Divider(color: colors.borderSubtle, height: 1),
                      _buildDetailRow(context, 'Record ID', '#${txn.id}'),
                    ],
                  ),
                ),

                const SizedBox(height: 14),

                // Ask Richie Contextual Action
                DecoratedBox(
                  decoration: BoxDecoration(
                    gradient: LinearGradient(colors: colors.richieGradient),
                    borderRadius: BorderRadius.circular(30),
                  ),
                  child: FilledButton.icon(
                    onPressed: () {
                      RichieChatSheet.show(
                        context,
                        initialPrompt:
                            'Can you review my $displayAmount payment at ${txn.merchant}?',
                      );
                    },
                    style: FilledButton.styleFrom(
                      backgroundColor: Colors.transparent,
                      foregroundColor: Colors.white,
                      elevation: 0,
                      shape: const StadiumBorder(),
                    ),
                    icon: const Icon(Icons.auto_awesome_rounded, size: 17),
                    label: const Text('Ask Richie about this payment'),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
