import 'package:flutter/material.dart';

import '../config/app_theme.dart';

class RiskScoreBadge extends StatelessWidget {
  final double score;
  final double threshold;
  final bool compact;

  const RiskScoreBadge({
    super.key,
    required this.score,
    this.threshold = 0.65,
    this.compact = false,
  });

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);

    Color bg;
    Color fg;
    String label;
    IconData icon;

    if (score >= 0.80) {
      bg = colors.riskCriticalBg;
      fg = colors.riskCritical;
      label = 'CRITICAL';
      icon = Icons.local_fire_department_rounded;
    } else if (score >= threshold) {
      bg = colors.riskHighBg;
      fg = colors.riskHigh;
      label = 'HIGH RISK';
      icon = Icons.warning_amber_rounded;
    } else if (score >= 0.35) {
      bg = colors.riskMediumBg;
      fg = colors.riskMedium;
      label = 'ELEVATED';
      icon = Icons.bolt_rounded;
    } else {
      bg = colors.riskLowBg;
      fg = colors.riskLow;
      label = 'LOW RISK';
      icon = Icons.verified_user_rounded;
    }

    final percentStr = '${(score * 100).toStringAsFixed(1)}%';

    if (compact) {
      return Container(
        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 4),
        decoration: BoxDecoration(
          color: bg,
          borderRadius: BorderRadius.circular(20),
          border: Border.all(color: fg.withValues(alpha: 0.25)),
        ),
        child: Text(
          percentStr,
          style: TextStyle(
            color: fg,
            fontSize: 11,
            fontWeight: FontWeight.w700,
            fontFeatures: AppTheme.tabularFigures,
          ),
        ),
      );
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: fg.withValues(alpha: 0.28)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 12.5, color: fg),
          const SizedBox(width: 4),
          Flexible(
            child: Text(
              '$label ($percentStr)',
              style: TextStyle(
                color: fg,
                fontSize: 11,
                fontWeight: FontWeight.w700,
                fontFeatures: AppTheme.tabularFigures,
              ),
              overflow: TextOverflow.ellipsis,
            ),
          ),
        ],
      ),
    );
  }
}

class AlertStatusBadge extends StatelessWidget {
  final String status;

  const AlertStatusBadge({super.key, required this.status});

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);

    Color bg;
    Color fg;
    String label;

    switch (status.toLowerCase()) {
      case 'open':
        bg = colors.riskCriticalBg;
        fg = colors.riskCritical;
        label = 'Open';
        break;
      case 'in_review':
        bg = colors.riskMediumBg;
        fg = colors.riskMedium;
        label = 'In Review';
        break;
      case 'resolved':
        bg = colors.riskLowBg;
        fg = colors.riskLow;
        label = 'Resolved';
        break;
      default:
        bg = colors.surfaceMuted;
        fg = colors.textSecondary;
        label = status;
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4.5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: fg.withValues(alpha: 0.24)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 6,
            height: 6,
            decoration: BoxDecoration(color: fg, shape: BoxShape.circle),
          ),
          const SizedBox(width: 5),
          Text(
            label,
            style: TextStyle(
              color: fg,
              fontSize: 11,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

class VerdictBadge extends StatelessWidget {
  final String verdict;

  const VerdictBadge({super.key, required this.verdict});

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);

    Color bg;
    Color fg;
    String label;
    IconData icon;

    switch (verdict.toLowerCase()) {
      case 'confirmed_fraud':
        bg = colors.riskCriticalBg;
        fg = colors.riskCritical;
        label = 'Confirmed Fraud';
        icon = Icons.block_rounded;
        break;
      case 'false_positive':
        bg = colors.riskLowBg;
        fg = colors.riskLow;
        label = 'False Positive';
        icon = Icons.check_circle_rounded;
        break;
      case 'needs_info':
        bg = colors.riskMediumBg;
        fg = colors.riskMedium;
        label = 'Needs Info';
        icon = Icons.schedule_rounded;
        break;
      default:
        bg = colors.surfaceMuted;
        fg = colors.textSecondary;
        label = verdict;
        icon = Icons.info_outline_rounded;
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4.5),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: fg.withValues(alpha: 0.25)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 12.5, color: fg),
          const SizedBox(width: 4),
          Text(
            label,
            style: TextStyle(
              color: fg,
              fontSize: 11,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}

/// Visual multi-zone gauge showing how risky a payment looks in plain terms.
class RiskMeterGauge extends StatelessWidget {
  final double score;
  final double threshold;

  const RiskMeterGauge({
    super.key,
    required this.score,
    this.threshold = 0.65,
  });

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final clamped = score.clamp(0.0, 1.0);
    final Color indicatorColor = clamped >= 0.80
        ? colors.riskCritical
        : (clamped >= threshold
              ? colors.riskHigh
              : (clamped >= 0.35 ? colors.riskMedium : colors.riskLow));

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        LayoutBuilder(
          builder: (context, constraints) {
            final width = constraints.maxWidth;
            final markerLeft = ((width - 14) * clamped).clamp(0.0, width - 14);
            return SizedBox(
              height: 16,
              child: Stack(
                alignment: Alignment.centerLeft,
                children: [
                  Container(
                    height: 8,
                    decoration: BoxDecoration(
                      borderRadius: BorderRadius.circular(6),
                      gradient: LinearGradient(
                        colors: [
                          colors.emerald,
                          colors.amber,
                          colors.tangerine,
                          colors.riskCritical,
                        ],
                      ),
                    ),
                  ),
                  Positioned(
                    left: markerLeft,
                    child: Container(
                      width: 14,
                      height: 14,
                      decoration: BoxDecoration(
                        color: colors.surface,
                        shape: BoxShape.circle,
                        border: Border.all(color: indicatorColor, width: 3.5),
                        boxShadow: colors.cardShadow,
                      ),
                    ),
                  ),
                ],
              ),
            );
          },
        ),
        const SizedBox(height: 5),
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            Text(
              'Normal',
              style: TextStyle(
                color: colors.emerald,
                fontSize: 10.5,
                fontWeight: FontWeight.w600,
              ),
            ),
            Text(
              'Caution',
              style: TextStyle(
                color: colors.amber,
                fontSize: 10.5,
                fontWeight: FontWeight.w600,
              ),
            ),
            Text(
              'High Alert',
              style: TextStyle(
                color: colors.riskCritical,
                fontSize: 10.5,
                fontWeight: FontWeight.w600,
              ),
            ),
          ],
        ),
      ],
    );
  }
}
