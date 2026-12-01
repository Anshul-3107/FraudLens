import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../config/app_theme.dart';
import '../models/transaction.dart';
import '../providers/currency_provider.dart';

class TransactionCard extends StatelessWidget {
  final TransactionModel transaction;
  final VoidCallback? onTap;
  final bool compact;

  const TransactionCard({
    super.key,
    required this.transaction,
    this.onTap,
    this.compact = false,
  });

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final currencyProvider = context.watch<CurrencyProvider>();
    final timeFormat = DateFormat('h:mm a');
    final dateFormat = DateFormat('MMM d');
    final isFlagged = transaction.hasAlert;
    final isUnregistered = transaction.cardLabel.toLowerCase().contains(
      'unregistered',
    );

    final catColor = colors.getCategoryColor(transaction.category);
    final catBg = colors.getCategoryBg(transaction.category);
    final catIcon = colors.getCategoryIcon(transaction.category);

    final Color iconBg = isFlagged
        ? colors.riskCriticalBg
        : (transaction.isReceived ? colors.riskLowBg : catBg);

    final Color iconColor = isFlagged
        ? colors.riskCritical
        : (transaction.isReceived ? colors.riskLow : catColor);

    final IconData iconData = isFlagged
        ? Icons.priority_high_rounded
        : (transaction.isReceived ? Icons.south_west_rounded : catIcon);

    final amountStr =
        '${transaction.isReceived ? '+' : ''}${currencyProvider.format(transaction.amount, isSourceUsd: transaction.isSourceUsd)}';

    final friendlyCat = AppColors.friendlyCategoryName(transaction.category);
    final timeLabel =
        '${dateFormat.format(transaction.occurredAt)} · ${timeFormat.format(transaction.occurredAt)}';

    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 15, vertical: 13),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.center,
          children: [
            Container(
              width: 44,
              height: 44,
              decoration: BoxDecoration(
                color: iconBg,
                borderRadius: BorderRadius.circular(14),
                border: Border.all(
                  color: iconColor.withValues(alpha: colors.isDark ? 0.28 : 0.2),
                ),
              ),
              child: Icon(iconData, size: 20, color: iconColor),
            ),
            const SizedBox(width: 12),

            // Merchant & Subtitle
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    transaction.merchant,
                    style: TextStyle(
                      color: colors.textPrimary,
                      fontSize: 14.5,
                      fontWeight: FontWeight.w600,
                      letterSpacing: -0.1,
                    ),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                  const SizedBox(height: 3.5),
                  Row(
                    children: [
                      Flexible(
                        child: Text(
                          '$friendlyCat · $timeLabel',
                          style: TextStyle(
                            color: colors.textMuted,
                            fontSize: 12,
                          ),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      if (transaction.merchLat != null &&
                          transaction.merchLong != null) ...[
                        const SizedBox(width: 4),
                        Icon(
                          Icons.location_on_rounded,
                          size: 12.5,
                          color: colors.cyan,
                        ),
                      ],
                    ],
                  ),
                  if (isUnregistered) ...[
                    const SizedBox(height: 4),
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 7,
                        vertical: 2,
                      ),
                      decoration: BoxDecoration(
                        color: colors.amberBg,
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Text(
                        'Unlinked account',
                        style: TextStyle(
                          color: colors.amber,
                          fontSize: 10.5,
                          fontWeight: FontWeight.w600,
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                ],
              ),
            ),
            const SizedBox(width: 10),

            // Amount & Status / Account Right Column
            ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 122),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                mainAxisSize: MainAxisSize.min,
                children: [
                  FittedBox(
                    fit: BoxFit.scaleDown,
                    alignment: Alignment.centerRight,
                    child: Text(
                      amountStr,
                      style: TextStyle(
                        color: transaction.isReceived
                            ? colors.riskLow
                            : (isFlagged
                                  ? colors.riskCritical
                                  : colors.textPrimary),
                        fontSize: 14.5,
                        fontWeight: FontWeight.w700,
                        letterSpacing: -0.2,
                        fontFeatures: AppTheme.tabularFigures,
                      ),
                      maxLines: 1,
                    ),
                  ),
                  const SizedBox(height: 4),
                  if (isFlagged)
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 8,
                        vertical: 2.5,
                      ),
                      decoration: BoxDecoration(
                        color: colors.riskCriticalBg,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(
                          color: colors.riskCritical.withValues(alpha: 0.25),
                        ),
                      ),
                      child: Text(
                        'Needs review',
                        style: TextStyle(
                          color: colors.riskCritical,
                          fontSize: 10.5,
                          fontWeight: FontWeight.w700,
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                    )
                  else
                    Text(
                      transaction.cardLabel,
                      style: TextStyle(color: colors.textMuted, fontSize: 11.5),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
