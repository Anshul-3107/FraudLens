import 'package:flutter/material.dart';

import '../config/app_theme.dart';
import '../screens/chat/richie_chat_sheet.dart';

/// Global warm matte coral Floating Action Button for Ask Richie (no neon glow).
class RichieFloatingButton extends StatelessWidget {
  final String? initialPrompt;

  const RichieFloatingButton({super.key, this.initialPrompt});

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final fillColors = colors.isDark
        ? const [Color(0xFFD65A45), Color(0xFFDD7B3F)]
        : const [Color(0xFFEA5D45), Color(0xFFF08243)];

    return DecoratedBox(
      decoration: BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: fillColors,
        ),
        borderRadius: BorderRadius.circular(30),
        border: Border.all(
          color: Colors.white.withValues(alpha: colors.isDark ? 0.14 : 0.22),
          width: 1,
        ),
        boxShadow: [
          BoxShadow(
            color: Colors.black.withValues(alpha: colors.isDark ? 0.34 : 0.14),
            blurRadius: 8,
            offset: const Offset(0, 3),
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
        splashColor: Colors.white.withValues(alpha: 0.14),
        elevation: 0,
        focusElevation: 0,
        hoverElevation: 0,
        highlightElevation: 0,
        shape: const StadiumBorder(),
        icon: const Icon(Icons.auto_awesome_rounded, size: 18),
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
