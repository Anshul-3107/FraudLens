import 'package:flutter/material.dart';

import '../config/app_theme.dart';
import '../screens/chat/richie_chat_sheet.dart';

/// Global warm Sunset Coral -> Marigold Floating Action Button for Ask Richie.
class RichieFloatingButton extends StatelessWidget {
  final String? initialPrompt;

  const RichieFloatingButton({super.key, this.initialPrompt});

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);

    return DecoratedBox(
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: colors.richieGradient,
        ),
        borderRadius: BorderRadius.circular(30),
        boxShadow: [
          BoxShadow(
            color: colors.coral.withValues(alpha: colors.isDark ? 0.35 : 0.32),
            blurRadius: 14,
            offset: const Offset(0, 6),
          ),
        ],
      ),
      child: FloatingActionButton.extended(
        heroTag: 'richie_global_fab',
        onPressed: () => RichieChatSheet.show(
          context,
          initialPrompt: initialPrompt,
        ),
        backgroundColor: Colors.transparent,
        foregroundColor: Colors.white,
        elevation: 0,
        focusElevation: 0,
        hoverElevation: 0,
        highlightElevation: 0,
        shape: const StadiumBorder(),
        icon: const Icon(Icons.auto_awesome_rounded, size: 19),
        label: const Text(
          'Ask Richie',
          style: TextStyle(
            fontWeight: FontWeight.w700,
            fontSize: 13.5,
            letterSpacing: -0.1,
          ),
        ),
      ),
    );
  }
}
