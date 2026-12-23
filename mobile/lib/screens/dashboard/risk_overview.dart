import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../../config/app_theme.dart';
import '../../models/summary.dart';
import '../../widgets/lens_shield.dart';

class RiskOverview extends StatelessWidget {
  const RiskOverview({
    super.key,
    required this.summary,
    required this.filtered,
    required this.stale,
    required this.onActivity,
    required this.onAlerts,
  });

  final SummaryModel summary;
  final bool filtered;
  final bool stale;
  final VoidCallback onActivity;
  final VoidCallback onAlerts;

  @override
  Widget build(BuildContext context) {
    final alerts = summary.alertsByStatus;
    final count = summary.transactionCount;
    final warning = alerts.open > 0;
    final headline = warning
        ? '${alerts.open} ${alerts.open == 1 ? 'payment needs' : 'payments need'} review'
        : count == 0
        ? filtered
              ? 'No matching payments'
              : 'No payments yet'
        : alerts.inReview > 0
        ? 'Review in progress'
        : 'No open alerts';
    final accent = warning ? const Color(0xFFFFC89E) : const Color(0xFFF4D598);
    final narrow =
        MediaQuery.sizeOf(context).width < 360 ||
        MediaQuery.textScalerOf(context).scale(16) > 20;
    final figures = NumberFormat.decimalPattern();
    final items = [
      ('Payments', count, onActivity),
      ('In review', alerts.inReview, onAlerts),
      ('Resolved', alerts.resolved, onAlerts),
    ];
    return DecoratedBox(
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: warning
              ? const [Color(0xFF552932), Color(0xFF341F2B), Color(0xFF241C26)]
              : const [Color(0xFF51432F), Color(0xFF332F2A), Color(0xFF222226)],
        ),
        borderRadius: BorderRadius.circular(26),
        border: Border.all(color: accent.withValues(alpha: .22)),
      ),
      child: Column(
        children: [
          Material(
            type: MaterialType.transparency,
            child: InkWell(
              borderRadius: BorderRadius.circular(24),
              onTap: onActivity,
              child: Padding(
                padding: EdgeInsets.fromLTRB(narrow ? 14 : 20, 12, 10, 10),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            stale
                                ? 'LAST UPDATE'
                                : filtered
                                ? 'FILTERED VIEW'
                                : 'PAYMENT REVIEW',
                            style: TextStyle(
                              color: accent,
                              fontSize: 11,
                              fontWeight: FontWeight.w800,
                              letterSpacing: 1.7,
                            ),
                          ),
                          const SizedBox(height: 7),
                          Semantics(
                            liveRegion: true,
                            header: true,
                            child: Text(
                              headline,
                              style: TextStyle(
                                color: Colors.white,
                                fontSize: narrow ? 21 : 25,
                                height: 1.12,
                                fontWeight: FontWeight.w800,
                                letterSpacing: -.7,
                              ),
                            ),
                          ),
                          const SizedBox(height: 7),
                          Text(
                            stale
                                ? 'Refresh to see the latest activity.'
                                : warning
                                ? (alerts.open == 1
                                      ? 'See why this payment was flagged.'
                                      : 'See why these payments were flagged.')
                                : count == 0
                                ? filtered
                                      ? 'Try a different date or card.'
                                      : 'Check your first payment for unusual activity.'
                                : alerts.inReview > 0
                                ? 'Open Alerts to continue your review.'
                                : 'No payments are waiting for review.',
                            style: const TextStyle(
                              fontSize: 13,
                              height: 1.4,
                              color: Color(0xFFFFF8EB),
                            ),
                          ),
                        ],
                      ),
                    ),
                    if (MediaQuery.textScalerOf(context).scale(16) <
                        (narrow ? 20 : 26))
                      LensShield(
                        size: narrow ? 76 : 112,
                        warning: warning,
                        empty: count == 0,
                      ),
                  ],
                ),
              ),
            ),
          ),
          const Divider(
            height: 1,
            indent: 18,
            endIndent: 18,
            color: Color(0x33FFFFFF),
          ),
          Material(
            type: MaterialType.transparency,
            child: Row(
              children: [
                for (final item in items) ...[
                  if (item != items.first)
                    const SizedBox(
                      height: 30,
                      child: VerticalDivider(
                        width: 1,
                        color: Color(0x33FFFFFF),
                      ),
                    ),
                  Expanded(
                    child: InkWell(
                      borderRadius: BorderRadius.circular(20),
                      onTap: item.$3,
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          vertical: 13,
                          horizontal: 4,
                        ),
                        child: Column(
                          children: [
                            FittedBox(
                              fit: BoxFit.scaleDown,
                              child: Text(
                                figures.format(item.$2),
                                style: const TextStyle(
                                  fontFeatures: AppTheme.tabularFigures,
                                  fontSize: 19,
                                  fontWeight: FontWeight.w700,
                                  color: Colors.white,
                                ),
                              ),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              item.$1,
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                color: Color(0xFFEDE4D4),
                                fontSize: 12,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}
