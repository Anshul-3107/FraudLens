import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../config/app_theme.dart';

/// User-friendly date range selector combining 1-tap quick presets and calendar pickers
/// while outputting the YYYY-MM-DD strings expected by backend query parameters.
class DateRangeFilterSection extends StatelessWidget {
  final TextEditingController dateFromController;
  final TextEditingController dateToController;
  final VoidCallback onChanged;

  const DateRangeFilterSection({
    super.key,
    required this.dateFromController,
    required this.dateToController,
    required this.onChanged,
  });

  static final DateFormat _apiFormat = DateFormat('yyyy-MM-dd');

  void _applyPreset(int days) {
    final now = DateTime.now();
    final today = DateTime(now.year, now.month, now.day);
    final from = days == 0
        ? today
        : (days == -1
              ? DateTime(now.year, now.month, 1)
              : today.subtract(Duration(days: days - 1)));
    dateFromController.text = _apiFormat.format(from);
    dateToController.text = _apiFormat.format(today);
    onChanged();
  }

  Future<void> _pickDate(
    BuildContext context,
    TextEditingController controller,
  ) async {
    final now = DateTime.now();
    final parsed = DateTime.tryParse(controller.text.trim());
    final initial = parsed ?? now;

    final picked = await showDatePicker(
      context: context,
      initialDate: initial.isAfter(now) ? now : initial,
      firstDate: DateTime(2018),
      lastDate: DateTime(now.year + 2),
    );
    if (picked != null) {
      controller.text = _apiFormat.format(picked);
      onChanged();
    }
  }

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final now = DateTime.now();
    final todayStr = _apiFormat.format(now);
    final sevenDaysStr = _apiFormat.format(
      DateTime(now.year, now.month, now.day).subtract(const Duration(days: 6)),
    );
    final thirtyDaysStr = _apiFormat.format(
      DateTime(now.year, now.month, now.day).subtract(const Duration(days: 29)),
    );
    final monthStartStr = _apiFormat.format(DateTime(now.year, now.month, 1));

    final currentFrom = dateFromController.text.trim();
    final currentTo = dateToController.text.trim();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            _PresetChip(
              label: 'Today',
              selected: currentFrom == todayStr && currentTo == todayStr,
              color: colors.primarySoft,
              onTap: () => _applyPreset(0),
            ),
            _PresetChip(
              label: 'Last 7 days',
              selected: currentFrom == sevenDaysStr && currentTo == todayStr,
              color: colors.coral,
              onTap: () => _applyPreset(7),
            ),
            _PresetChip(
              label: 'Last 30 days',
              selected: currentFrom == thirtyDaysStr && currentTo == todayStr,
              color: colors.amber,
              onTap: () => _applyPreset(30),
            ),
            _PresetChip(
              label: 'This month',
              selected: currentFrom == monthStartStr && currentTo == todayStr,
              color: colors.violet,
              onTap: () => _applyPreset(-1),
            ),
          ],
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: TextField(
                controller: dateFromController,
                readOnly: true,
                onTap: () => _pickDate(context, dateFromController),
                decoration: InputDecoration(
                  labelText: 'From date',
                  hintText: 'Select start',
                  prefixIcon: const Icon(Icons.calendar_today_rounded, size: 17),
                  suffixIcon: dateFromController.text.isNotEmpty
                      ? IconButton(
                          icon: const Icon(Icons.close_rounded, size: 16),
                          onPressed: () {
                            dateFromController.clear();
                            onChanged();
                          },
                        )
                      : null,
                ),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: TextField(
                controller: dateToController,
                readOnly: true,
                onTap: () => _pickDate(context, dateToController),
                decoration: InputDecoration(
                  labelText: 'To date',
                  hintText: 'Select end',
                  prefixIcon: const Icon(Icons.event_rounded, size: 17),
                  suffixIcon: dateToController.text.isNotEmpty
                      ? IconButton(
                          icon: const Icon(Icons.close_rounded, size: 16),
                          onPressed: () {
                            dateToController.clear();
                            onChanged();
                          },
                        )
                      : null,
                ),
              ),
            ),
          ],
        ),
      ],
    );
  }
}

class _PresetChip extends StatelessWidget {
  final String label;
  final bool selected;
  final Color color;
  final VoidCallback onTap;

  const _PresetChip({
    required this.label,
    required this.selected,
    required this.color,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    return Material(
      color: selected
          ? color.withValues(alpha: colors.isDark ? 0.24 : 0.14)
          : colors.surfaceMuted,
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(20),
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 11, vertical: 6.5),
          decoration: BoxDecoration(
            borderRadius: BorderRadius.circular(20),
            border: Border.all(
              color: selected ? color : colors.border,
            ),
          ),
          child: Text(
            label,
            style: TextStyle(
              color: selected ? color : colors.textSecondary,
              fontSize: 12,
              fontWeight: FontWeight.w600,
            ),
          ),
        ),
      ),
    );
  }
}
