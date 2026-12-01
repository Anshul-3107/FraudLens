import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../config/app_theme.dart';
import '../../providers/card_provider.dart';
import '../../providers/dashboard_provider.dart';
import '../../providers/transaction_provider.dart';
import '../../widgets/empty_state.dart';
import '../../widgets/error_view.dart';
import '../../widgets/loading_indicator.dart';
import '../profile/profile_screen.dart';
import 'link_account_screen.dart';

class CardsListScreen extends StatefulWidget {
  final Function(int tabIndex)? onNavigateTab;

  const CardsListScreen({super.key, this.onNavigateTab});

  @override
  State<CardsListScreen> createState() => _CardsListScreenState();
}

class _CardsListScreenState extends State<CardsListScreen> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final cardProvider = context.read<CardProvider>();
      if (cardProvider.cards.isEmpty) {
        cardProvider.loadCards();
      }
    });
  }

  String _accountInitials(String label) {
    final cleaned = label.trim().toUpperCase();
    if (cleaned.isEmpty) return 'AC';
    final words = cleaned
        .split(RegExp(r'\s+'))
        .where((w) => w.isNotEmpty)
        .toList();
    if (words.length >= 2 && words[0].isNotEmpty && words[1].isNotEmpty) {
      final first = words[0][0];
      final second = words[1][0];
      if (RegExp(r'[A-Z]').hasMatch(first) &&
          RegExp(r'[A-Z]').hasMatch(second)) {
        return '$first$second';
      }
    }
    final alpha = cleaned.replaceAll(RegExp(r'[^A-Z]'), '');
    if (alpha.length >= 2) return alpha.substring(0, 2);
    if (alpha.length == 1) return alpha;
    return 'AC';
  }

  Future<void> _openLinkBank() async {
    await Navigator.push(
      context,
      MaterialPageRoute(builder: (_) => const LinkAccountScreen()),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final cardProvider = context.watch<CardProvider>();

    return Scaffold(
      backgroundColor: colors.background,
      appBar: AppBar(
        title: const Text('Accounts'),
        actions: [
          IconButton(
            icon: Container(
              padding: const EdgeInsets.all(6),
              decoration: BoxDecoration(
                color: colors.primaryBg,
                borderRadius: BorderRadius.circular(10),
              ),
              child: Icon(
                Icons.add_rounded,
                size: 19,
                color: colors.primarySoft,
              ),
            ),
            tooltip: 'Link bank or card',
            onPressed: _openLinkBank,
          ),
          IconButton(
            icon: const Icon(Icons.settings_outlined),
            tooltip: 'Account & Settings',
            onPressed: () {
              Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const ProfileScreen()),
              );
            },
          ),
          IconButton(
            icon: const Icon(Icons.refresh_rounded),
            tooltip: 'Refresh',
            onPressed: () => cardProvider.loadCards(),
          ),
        ],
      ),
      body: cardProvider.isLoading && cardProvider.cards.isEmpty
          ? const FintechLoadingIndicator(label: 'Loading accounts...')
          : cardProvider.errorMessage != null && cardProvider.cards.isEmpty
          ? ErrorView(
              message: cardProvider.errorMessage!,
              onRetry: () => cardProvider.loadCards(),
            )
          : cardProvider.cards.isEmpty
          ? EmptyStateView(
              icon: Icons.account_balance_wallet_outlined,
              title: 'No Accounts Linked',
              message:
                  'Link a bank account or card, or let FraudLens automatically add accounts from payment notifications.',
              actionLabel: 'Link bank account',
              onAction: _openLinkBank,
            )
          : RefreshIndicator(
              onRefresh: () => cardProvider.loadCards(),
              color: colors.primarySoft,
              child: Center(
                child: ConstrainedBox(
                  constraints: const BoxConstraints(maxWidth: 720),
                  child: ListView.separated(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 96),
                    itemCount: cardProvider.cards.length,
                    separatorBuilder: (_, _) => const SizedBox(height: 14),
                    itemBuilder: (context, index) {
                      final card = cardProvider.cards[index];
                      final isUnregistered = card.label.toLowerCase().contains(
                        'unregistered',
                      );
                      final gradColors = colors.getBankCardGradient(
                        card.label,
                        index,
                      );

                      return Container(
                        decoration: BoxDecoration(
                          color: colors.surface,
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(color: colors.border),
                          boxShadow: colors.cardShadow,
                        ),
                        clipBehavior: Clip.antiAlias,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            // Colorful Virtual Card Header
                            Container(
                              width: double.infinity,
                              padding: const EdgeInsets.all(16),
                              decoration: BoxDecoration(
                                gradient: LinearGradient(
                                  begin: Alignment.topLeft,
                                  end: Alignment.bottomRight,
                                  colors: gradColors,
                                ),
                              ),
                              child: Row(
                                children: [
                                  Container(
                                    width: 44,
                                    height: 44,
                                    decoration: BoxDecoration(
                                      color: Colors.white.withValues(
                                        alpha: 0.22,
                                      ),
                                      borderRadius: BorderRadius.circular(13),
                                      border: Border.all(
                                        color: Colors.white.withValues(
                                          alpha: 0.32,
                                        ),
                                      ),
                                    ),
                                    alignment: Alignment.center,
                                    child: Text(
                                      _accountInitials(card.label),
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontSize: 15,
                                        fontWeight: FontWeight.w800,
                                      ),
                                    ),
                                  ),
                                  const SizedBox(width: 12),
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                        Text(
                                          card.label,
                                          style: const TextStyle(
                                            color: Colors.white,
                                            fontSize: 15.5,
                                            fontWeight: FontWeight.w700,
                                          ),
                                          maxLines: 1,
                                          overflow: TextOverflow.ellipsis,
                                        ),
                                        const SizedBox(height: 5),
                                        Container(
                                          padding: const EdgeInsets.symmetric(
                                            horizontal: 8,
                                            vertical: 3,
                                          ),
                                          decoration: BoxDecoration(
                                            color: Colors.white.withValues(
                                              alpha: 0.2,
                                            ),
                                            borderRadius: BorderRadius.circular(
                                              12,
                                            ),
                                          ),
                                          child: Row(
                                            mainAxisSize: MainAxisSize.min,
                                            children: [
                                              Icon(
                                                isUnregistered
                                                    ? Icons.radar_rounded
                                                    : Icons.verified_rounded,
                                                size: 12,
                                                color: Colors.white,
                                              ),
                                              const SizedBox(width: 5),
                                              Flexible(
                                                child: Text(
                                                  isUnregistered
                                                      ? 'Unlinked · Auto-captured'
                                                      : 'Protected · ID #${card.id}',
                                                  style: const TextStyle(
                                                    color: Colors.white,
                                                    fontSize: 11,
                                                    fontWeight: FontWeight.w600,
                                                  ),
                                                  maxLines: 1,
                                                  overflow:
                                                      TextOverflow.ellipsis,
                                                ),
                                              ),
                                            ],
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ],
                              ),
                            ),

                            // Clean Actions Footer on Pure Surface Plate
                            Padding(
                              padding: const EdgeInsets.symmetric(
                                horizontal: 14,
                                vertical: 12,
                              ),
                              child: SizedBox(
                                width: double.infinity,
                                child: Wrap(
                                  alignment: WrapAlignment.start,
                                  spacing: 8,
                                  runSpacing: 8,
                                  children: [
                                    OutlinedButton.icon(
                                      onPressed: () {
                                        context
                                            .read<TransactionProvider>()
                                            .setCard(card.id);
                                        widget.onNavigateTab?.call(1);
                                      },
                                      icon: Icon(
                                        Icons.receipt_long_outlined,
                                        size: 16,
                                        color: gradColors.first,
                                      ),
                                      label: const Text('Activity'),
                                      style: OutlinedButton.styleFrom(
                                        minimumSize: const Size(0, 38),
                                        padding: const EdgeInsets.symmetric(
                                          horizontal: 14,
                                          vertical: 8,
                                        ),
                                        side: BorderSide(
                                          color: gradColors.first.withValues(
                                            alpha: 0.35,
                                          ),
                                        ),
                                        textStyle: const TextStyle(
                                          fontSize: 12.5,
                                          fontWeight: FontWeight.w600,
                                        ),
                                      ),
                                    ),
                                    OutlinedButton.icon(
                                      onPressed: () {
                                        context
                                            .read<DashboardProvider>()
                                            .setCardFilter(card);
                                        widget.onNavigateTab?.call(0);
                                      },
                                      icon: Icon(
                                        Icons.bar_chart_rounded,
                                        size: 16,
                                        color: colors.primarySoft,
                                      ),
                                      label: const Text('Insights'),
                                      style: OutlinedButton.styleFrom(
                                        minimumSize: const Size(0, 38),
                                        padding: const EdgeInsets.symmetric(
                                          horizontal: 14,
                                          vertical: 8,
                                        ),
                                        side: BorderSide(
                                          color: colors.primarySoft.withValues(
                                            alpha: 0.35,
                                          ),
                                        ),
                                        textStyle: const TextStyle(
                                          fontSize: 12.5,
                                          fontWeight: FontWeight.w600,
                                        ),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
                ),
              ),
            ),
    );
  }
}
