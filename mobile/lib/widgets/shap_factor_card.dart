import 'package:flutter/material.dart';

import '../config/app_theme.dart';
import '../models/alert.dart';

class ShapFactorCard extends StatelessWidget {
  final ShapReason reason;

  const ShapFactorCard({super.key, required this.reason});

  IconData _getFactorIcon(String factor) {
    switch (factor.toLowerCase()) {
      case 'amount':
        return Icons.payments_outlined;
      case 'time':
        return Icons.schedule_rounded;
      case 'category':
        return Icons.storefront_outlined;
      case 'velocity':
        return Icons.bolt_rounded;
      case 'novelty':
        return Icons.fiber_new_outlined;
      case 'rarity':
        return Icons.fingerprint_rounded;
      case 'location':
        return Icons.location_on_outlined;
      case 'mean_amount_7d':
        return Icons.payments_outlined;
      case 'merchant_share':
        return Icons.storefront_outlined;
      case 'spend_acceleration':
        return Icons.trending_up;
      case 'hour_share':
        return Icons.schedule_rounded;
      case 'txn_count_10m':
        return Icons.bolt_rounded;
      case 'category_amount_ratio':
        return Icons.category_outlined;
      case 'amount_percentile':
        return Icons.leaderboard_outlined;
      case 'merchant_days_since':
        return Icons.history;
      case 'amount_cv':
        return Icons.show_chart;
      default:
        return Icons.analytics_outlined;
    }
  }

  String _formatFactorTitle(String factor) {
    switch (factor.toLowerCase()) {
      case 'amount':
        return 'Spend Amount Anomaly';
      case 'time':
        return 'Temporal Risk Pattern';
      case 'category':
        return 'Spending Category';
      case 'velocity':
        return 'Transaction Velocity';
      case 'novelty':
        return 'Novelty / First-time';
      case 'rarity':
        return 'Multivariate Rarity';
      case 'location':
        return 'Geographic Distance';
      case 'mean_amount_7d':
        return '7-day average';
      case 'merchant_share':
        return 'Merchant history';
      case 'spend_acceleration':
        return 'Spending change';
      case 'hour_share':
        return 'Usual hours';
      case 'txn_count_10m':
        return '10-minute activity';
      case 'category_amount_ratio':
        return 'Category average';
      case 'amount_percentile':
        return 'Amount ranking';
      case 'merchant_days_since':
        return 'Last payment';
      case 'amount_cv':
        return 'Amount variation';
      default:
        return factor.toUpperCase();
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final normalizedImpact = (reason.impact / 1.5).clamp(0.06, 1.0);
    final factorColor = colors.getFactorColor(reason.factor);
    final factorBg = colors.getFactorBg(reason.factor);

    return Container(
      margin: const EdgeInsets.only(bottom: 10),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: colors.isDark ? colors.surfaceElevated : colors.surfaceMuted.withValues(alpha: 0.65),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: factorColor.withValues(alpha: 0.22)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Container(
                width: 28,
                height: 28,
                decoration: BoxDecoration(
                  color: factorBg,
                  borderRadius: BorderRadius.circular(8),
                ),
                child: Icon(
                  _getFactorIcon(reason.factor),
                  size: 15,
                  color: factorColor,
                ),
              ),
              const SizedBox(width: 9),
              Expanded(
                child: Text(
                  _formatFactorTitle(reason.factor),
                  style: TextStyle(
                    color: colors.textPrimary,
                    fontSize: 13,
                    fontWeight: FontWeight.w600,
                  ),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ),
              const SizedBox(width: 8),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
                decoration: BoxDecoration(
                  color: factorBg,
                  borderRadius: BorderRadius.circular(10),
                ),
                child: Text(
                  '+${reason.impact.toStringAsFixed(2)} Risk Impact',
                  style: TextStyle(
                    color: factorColor,
                    fontSize: 10.5,
                    fontWeight: FontWeight.w700,
                    fontFeatures: AppTheme.tabularFigures,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            reason.text,
            style: TextStyle(
              color: colors.textSecondary,
              fontSize: 12.5,
              height: 1.4,
            ),
          ),
          const SizedBox(height: 8),
          ClipRRect(
            borderRadius: BorderRadius.circular(4),
            child: LinearProgressIndicator(
              value: normalizedImpact,
              backgroundColor: factorBg,
              valueColor: AlwaysStoppedAnimation<Color>(factorColor),
              minHeight: 5,
            ),
          ),
        ],
      ),
    );
  }
}
