import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../config/app_theme.dart';
import '../models/summary.dart';
import '../providers/currency_provider.dart';

class MonthlySpendChart extends StatelessWidget {
  final List<MonthlySpend> monthlyData;
  final bool isSourceUsd;

  const MonthlySpendChart({
    super.key,
    required this.monthlyData,
    this.isSourceUsd = true,
  });

  String _formatMonthLabel(String raw) {
    final parts = raw.split('-');
    if (parts.length == 2 && parts[0].length >= 4) {
      final monthNum = int.tryParse(parts[1]);
      if (monthNum != null && monthNum >= 1 && monthNum <= 12) {
        final dt = DateTime(int.tryParse(parts[0]) ?? 2026, monthNum);
        return DateFormat("MMM ''yy").format(dt);
      }
      return '${parts[1]}/${parts[0].substring(2)}';
    }
    return raw;
  }

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final currencyProvider = context.watch<CurrencyProvider>();

    if (monthlyData.isEmpty) {
      return Container(
        height: 150,
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: colors.surfaceMuted.withValues(alpha: 0.5),
          borderRadius: BorderRadius.circular(14),
        ),
        child: Text(
          'No monthly activity yet.',
          style: TextStyle(color: colors.textMuted, fontSize: 13),
        ),
      );
    }

    final data = monthlyData.length > 8
        ? monthlyData.sublist(monthlyData.length - 8)
        : monthlyData;

    if (data.length == 1) {
      final month = data.single;
      return Row(
        children: [
          Icon(
            Icons.calendar_month_outlined,
            size: 18,
            color: colors.primarySoft,
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Text(
              '${_formatMonthLabel(month.month)}  /  ${month.count} ${month.count == 1 ? 'payment' : 'payments'}',
              style: TextStyle(color: colors.textSecondary, fontSize: 13),
            ),
          ),
        ],
      );
    }

    final maxLabels =
        ((MediaQuery.sizeOf(context).width - 132) /
                MediaQuery.textScalerOf(context).scale(44))
            .floor()
            .clamp(2, 8);
    final labelCount = data.length.clamp(2, maxLabels);
    final visibleLabels = {
      for (var i = 0; i < labelCount; i++)
        (i * (data.length - 1) / (labelCount - 1)).round(),
    };

    double maxSpend = 0;
    final convertedTotals = <double>[];
    for (final m in data) {
      final displayTotal = isSourceUsd
          ? currencyProvider.convertFromUsd(m.total)
          : m.total;
      convertedTotals.add(displayTotal);
      if (displayTotal > maxSpend) maxSpend = displayTotal;
    }
    final maxY = maxSpend > 0 ? maxSpend * 1.18 : 1.0;

    final spots = <FlSpot>[];
    for (int i = 0; i < data.length; i++) {
      spots.add(FlSpot(i.toDouble(), convertedTotals[i]));
    }

    final double safeMaxX = data.length <= 1
        ? 1.0
        : (data.length - 1).toDouble();

    final lineGradient = LinearGradient(
      colors: [
        colors.primarySoft,
        colors.isDark ? const Color(0xFFF8DEAC) : const Color(0xFFA47B37),
      ],
    );

    return SizedBox(
      height: 184,
      child: LineChart(
        LineChartData(
          lineTouchData: LineTouchData(
            enabled: true,
            handleBuiltInTouches: true,
            touchTooltipData: LineTouchTooltipData(
              getTooltipColor: (_) =>
                  colors.isDark ? colors.surfaceElevated : colors.textPrimary,
              tooltipBorderRadius: BorderRadius.circular(10),
              getTooltipItems: (touchedSpots) {
                return touchedSpots.map((spot) {
                  final idx = spot.x.toInt();
                  final monthLabel = idx >= 0 && idx < data.length
                      ? _formatMonthLabel(data[idx].month)
                      : '';
                  final amountLabel = currencyProvider.formatCompact(
                    spot.y,
                    isSourceUsd: false,
                  );
                  return LineTooltipItem(
                    '$monthLabel\n$amountLabel',
                    const TextStyle(
                      color: Colors.white,
                      fontWeight: FontWeight.w700,
                      fontSize: 11.5,
                    ),
                  );
                }).toList();
              },
            ),
          ),
          gridData: FlGridData(
            show: true,
            drawVerticalLine: false,
            horizontalInterval: maxY / 4 > 0 ? maxY / 4 : 25,
            getDrawingHorizontalLine: (value) => FlLine(
              color: colors.borderSubtle,
              strokeWidth: 1,
              dashArray: [4, 4],
            ),
          ),
          titlesData: FlTitlesData(
            leftTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                reservedSize: 52,
                interval: maxY / 4 > 0 ? maxY / 4 : 25,
                getTitlesWidget: (value, meta) {
                  if (value == 0) return const SizedBox.shrink();
                  return Padding(
                    padding: const EdgeInsets.only(right: 6),
                    child: Text(
                      currencyProvider.formatCompact(value, isSourceUsd: false),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        color: colors.textMuted,
                        fontSize: 10.5,
                        fontWeight: FontWeight.w500,
                        fontFeatures: AppTheme.tabularFigures,
                      ),
                    ),
                  );
                },
              ),
            ),
            bottomTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                reservedSize: 26,
                interval: 1,
                getTitlesWidget: (value, meta) {
                  final index = value.toInt();
                  if (value == index && index >= 0 && index < data.length) {
                    if (!visibleLabels.contains(index)) {
                      return const SizedBox.shrink();
                    }
                    final monthStr = data[index].month;
                    final parts = monthStr.split('-');
                    final label = parts.length == 2 && parts[0].length >= 4
                        ? '${parts[1]}/${parts[0].substring(2)}'
                        : monthStr;
                    return Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(
                        label,
                        style: TextStyle(
                          color: colors.textMuted,
                          fontSize: 10.5,
                          fontWeight: FontWeight.w600,
                          fontFeatures: AppTheme.tabularFigures,
                        ),
                      ),
                    );
                  }
                  return const SizedBox.shrink();
                },
              ),
            ),
            rightTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: false),
            ),
            topTitles: const AxisTitles(
              sideTitles: SideTitles(showTitles: false),
            ),
          ),
          borderData: FlBorderData(show: false),
          minX: 0,
          maxX: safeMaxX,
          minY: 0,
          maxY: maxY,
          lineBarsData: [
            LineChartBarData(
              spots: spots,
              isCurved: data.length > 2,
              curveSmoothness: 0.24,
              preventCurveOverShooting: true,
              gradient: lineGradient,
              barWidth: 3.2,
              isStrokeCapRound: true,
              dotData: FlDotData(
                show: data.length <= 6,
                getDotPainter: (spot, percent, barData, index) =>
                    FlDotCirclePainter(
                      radius: 4.0,
                      color: index == data.length - 1
                          ? colors.coral
                          : colors.primarySoft,
                      strokeWidth: 2.2,
                      strokeColor: colors.surface,
                    ),
              ),
              belowBarData: BarAreaData(
                show: true,
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [
                    colors.primarySoft.withValues(
                      alpha: colors.isDark ? 0.28 : 0.22,
                    ),
                    colors.primarySoft.withValues(alpha: 0.01),
                    colors.surface.withValues(alpha: 0.0),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class CategorySpendBreakdown extends StatelessWidget {
  final List<CategorySpend> categories;
  final bool isSourceUsd;

  const CategorySpendBreakdown({
    super.key,
    required this.categories,
    this.isSourceUsd = true,
  });

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final currencyProvider = context.watch<CurrencyProvider>();

    if (categories.isEmpty) {
      return Container(
        height: 90,
        alignment: Alignment.center,
        decoration: BoxDecoration(
          color: colors.surfaceMuted.withValues(alpha: 0.5),
          borderRadius: BorderRadius.circular(14),
        ),
        child: Text(
          'No category spending recorded yet.',
          style: TextStyle(color: colors.textMuted, fontSize: 13),
        ),
      );
    }

    double maxTotal = 1.0;
    double sumAll = 0.0;
    for (final c in categories) {
      if (c.total > maxTotal) maxTotal = c.total;
      if (c.total > 0) sumAll += c.total;
    }

    final topCategories = categories.take(6).toList();
    final chartCategories = topCategories.where((c) => c.total > 0).toList();
    final remaining = categories
        .skip(6)
        .fold<double>(0, (total, c) => total + c.total);

    return Column(
      children: [
        if (chartCategories.length >= 2 && sumAll > 0) ...[
          SizedBox(
            height: 150,
            child: Stack(
              alignment: Alignment.center,
              children: [
                PieChart(
                  PieChartData(
                    sectionsSpace: 3,
                    centerSpaceRadius: 42,
                    startDegreeOffset: -90,
                    sections: [
                      for (final c in chartCategories)
                        PieChartSectionData(
                          value: c.total,
                          color: colors.getCategoryColor(c.category),
                          radius: 22,
                          showTitle: false,
                        ),
                      if (remaining > 0)
                        PieChartSectionData(
                          value: remaining,
                          color: colors.textMuted,
                          radius: 22,
                          showTitle: false,
                        ),
                    ],
                  ),
                ),
                Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      '${categories.length}',
                      style: TextStyle(
                        color: colors.textPrimary,
                        fontSize: 18,
                        fontWeight: FontWeight.w800,
                        fontFeatures: AppTheme.tabularFigures,
                      ),
                    ),
                    Text(
                      'Categories',
                      style: TextStyle(
                        color: colors.textMuted,
                        fontSize: 10.5,
                        fontWeight: FontWeight.w600,
                      ),
                    ),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: 14),
        ],
        ...topCategories.map((c) {
          final progress = (c.total / maxTotal).clamp(0.04, 1.0);
          final sharePercent = sumAll > 0
              ? ((c.total / sumAll) * 100).round().clamp(0, 100)
              : 0;
          final catColor = colors.getCategoryColor(c.category);
          final catBg = colors.getCategoryBg(c.category);
          final catIcon = colors.getCategoryIcon(c.category);
          final label = AppColors.friendlyCategoryName(c.category);
          final amountText = currencyProvider.format(
            c.total,
            isSourceUsd: isSourceUsd,
            decimalDigits: 0,
          );

          return Container(
            margin: const EdgeInsets.only(bottom: 10),
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            decoration: BoxDecoration(
              color: colors.isDark
                  ? colors.surfaceElevated
                  : colors.surfaceMuted.withValues(alpha: 0.45),
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: catColor.withValues(alpha: 0.16)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Container(
                      width: 34,
                      height: 34,
                      decoration: BoxDecoration(
                        color: catBg,
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Icon(catIcon, size: 17, color: catColor),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            label,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(
                              color: colors.textPrimary,
                              fontSize: 13.5,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                          if (sumAll > 0)
                            Text(
                              '$sharePercent% of spending',
                              maxLines: 1,
                              overflow: TextOverflow.ellipsis,
                              style: TextStyle(
                                color: catColor,
                                fontSize: 10.5,
                                fontWeight: FontWeight.w600,
                              ),
                            ),
                        ],
                      ),
                    ),
                    const SizedBox(width: 10),
                    ConstrainedBox(
                      constraints: const BoxConstraints(maxWidth: 135),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          FittedBox(
                            fit: BoxFit.scaleDown,
                            alignment: Alignment.centerRight,
                            child: Text(
                              amountText,
                              style: TextStyle(
                                color: colors.textPrimary,
                                fontSize: 13.5,
                                fontWeight: FontWeight.w700,
                                fontFeatures: AppTheme.tabularFigures,
                              ),
                              maxLines: 1,
                            ),
                          ),
                          Text(
                            '${NumberFormat.decimalPattern().format(c.count)} ${c.count == 1 ? 'payment' : 'payments'}',
                            style: TextStyle(
                              color: colors.textMuted,
                              fontSize: 11,
                            ),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                ClipRRect(
                  borderRadius: BorderRadius.circular(4),
                  child: LinearProgressIndicator(
                    value: progress,
                    backgroundColor: catBg,
                    valueColor: AlwaysStoppedAnimation<Color>(catColor),
                    minHeight: 5,
                  ),
                ),
              ],
            ),
          );
        }),
        if (remaining > 0)
          Padding(
            padding: const EdgeInsets.only(top: 4),
            child: Wrap(
              spacing: 8,
              children: [
                Icon(Icons.circle, color: colors.textMuted, size: 12),
                Text(
                  'Other categories',
                  style: TextStyle(color: colors.textSecondary),
                ),
                Text(
                  currencyProvider.format(remaining, isSourceUsd: isSourceUsd),
                  style: TextStyle(color: colors.textPrimary),
                ),
              ],
            ),
          ),
      ],
    );
  }
}
