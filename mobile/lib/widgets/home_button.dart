import 'package:flutter/material.dart';

import '../config/app_theme.dart';

class FraudLensHomeButton extends StatelessWidget {
  const FraudLensHomeButton({super.key, required this.onPressed});
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) => IconButton(
    tooltip: 'Home',
    onPressed: onPressed,
    icon: Container(
      width: 30,
      height: 30,
      decoration: BoxDecoration(
        gradient: LinearGradient(
          colors: AppColors.of(context).safeHeroGradient,
        ),
        borderRadius: BorderRadius.circular(9),
      ),
      child: const Icon(Icons.shield_outlined, size: 17, color: Colors.white),
    ),
  );
}
