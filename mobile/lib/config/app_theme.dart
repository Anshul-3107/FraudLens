import 'package:flutter/cupertino.dart';
import 'package:flutter/material.dart';

@immutable
class AppColors extends ThemeExtension<AppColors> {
  final Color background;
  final Color surface;
  final Color surfaceElevated;
  final Color surfaceMuted;
  final Color border;
  final Color borderSubtle;
  final Color textPrimary;
  final Color textSecondary;
  final Color textMuted;
  final Color bronze;
  final Color gold;
  final Color coral;
  final Color coralBg;
  final Color tangerine;
  final Color tangerineBg;
  final Color emerald;
  final Color emeraldDark;
  final Color riskCritical;
  final Color riskCriticalBg;
  final Color riskHigh;
  final Color riskHighBg;
  final Color riskMedium;
  final Color riskMediumBg;
  final Color riskLow;
  final Color riskLowBg;
  final Color indigo;
  final Color indigoBg;
  final Color violet;
  final Color violetBg;
  final Color cyan;
  final Color cyanBg;
  final Color amber;
  final Color amberBg;
  final Color rose;
  final Color roseBg;
  final bool isDark;

  const AppColors({
    required this.background,
    required this.surface,
    required this.surfaceElevated,
    required this.surfaceMuted,
    required this.border,
    required this.borderSubtle,
    required this.textPrimary,
    required this.textSecondary,
    required this.textMuted,
    required this.bronze,
    required this.gold,
    required this.coral,
    required this.coralBg,
    required this.tangerine,
    required this.tangerineBg,
    required this.emerald,
    required this.emeraldDark,
    required this.riskCritical,
    required this.riskCriticalBg,
    required this.riskHigh,
    required this.riskHighBg,
    required this.riskMedium,
    required this.riskMediumBg,
    required this.riskLow,
    required this.riskLowBg,
    required this.indigo,
    required this.indigoBg,
    required this.violet,
    required this.violetBg,
    required this.cyan,
    required this.cyanBg,
    required this.amber,
    required this.amberBg,
    required this.rose,
    required this.roseBg,
    required this.isDark,
  });

  static const AppColors light = AppColors(
    background: Color(0xFFF8F5EE),
    surface: Color(0xFFFFFFFF), // Crisp elevated white card
    surfaceElevated: Color(0xFFFFFDF9), // Warm cream highlight surface
    surfaceMuted: Color(0xFFF3EFEA), // Warm sand pill fill
    border: Color(0xFFE7E1D8), // Warm stone hairline
    borderSubtle: Color(0xFFF2EDE6), // Soft inner divider
    textPrimary: Color(0xFF211F1C),
    textSecondary: Color(0xFF57534E), // Warm Stone 600
    textMuted: Color(0xFF66615C),
    bronze: Color(0xFF805D22),
    gold: Color(0xFF977032),
    coral: Color(0xFFFF6B4A), // Warm Playful Coral
    coralBg: Color(0xFFFFEFEA),
    tangerine: Color(0xFFF97316), // Sunny Tangerine
    tangerineBg: Color(0xFFFFF3E6),
    emerald: Color(0xFF10B981), // Fresh Mint Emerald
    emeraldDark: Color(0xFF059669),
    riskCritical: Color(0xFFEF4444), // Warm Coral Red
    riskCriticalBg: Color(0xFFFEF2F2),
    riskHigh: Color(0xFFF97316), // Vibrant Tangerine
    riskHighBg: Color(0xFFFFF4ED),
    riskMedium: Color(0xFFF59E0B), // Marigold Honey
    riskMediumBg: Color(0xFFFFFBEB),
    riskLow: Color(0xFF10B981),
    riskLowBg: Color(0xFFECFDF5),
    indigo: Color(0xFF626981),
    indigoBg: Color(0xFFEEF2FF),
    violet: Color(0xFF876386),
    violetBg: Color(0xFFF5F3FF),
    cyan: Color(0xFF47757B),
    cyanBg: Color(0xFFECFEFF),
    amber: Color(0xFFF59E0B),
    amberBg: Color(0xFFFEF3C7),
    rose: Color(0xFFA6536A),
    roseBg: Color(0xFFFFE4E6),
    isDark: false,
  );

  static const AppColors dark = AppColors(
    background: Color(0xFF111113),
    surface: Color(0xFF1C1C1F),
    surfaceElevated: Color(0xFF252528),
    surfaceMuted: Color(0xFF2A292A),
    border: Color(0xFF383638),
    borderSubtle: Color(0xFF302F31),
    textPrimary: Color(0xFFFFF9ED),
    textSecondary: Color(0xFFCAC4B9),
    textMuted: Color(0xFFB1ABA2),
    bronze: Color(0xFF805D22),
    gold: Color(0xFFEBCB8B),
    coral: Color(0xFFFF7D61), // Luminous Sunset Coral
    coralBg: Color(0x28FF6B4A),
    tangerine: Color(0xFFFB923C), // Glowing Tangerine
    tangerineBg: Color(0x28FB923C),
    emerald: Color(0xFF34D399), // Luminous Mint Emerald
    emeraldDark: Color(0xFF10B981),
    riskCritical: Color(0xFFFB7185),
    riskCriticalBg: Color(0x26FB7185),
    riskHigh: Color(0xFFFB923C),
    riskHighBg: Color(0x26FB923C),
    riskMedium: Color(0xFFFBBF24),
    riskMediumBg: Color(0x26FBBF24),
    riskLow: Color(0xFF34D399),
    riskLowBg: Color(0x2634D399),
    indigo: Color(0xFFA2AECB),
    indigoBg: Color(0x26818CF8),
    violet: Color(0xFFCAB0CB),
    violetBg: Color(0x26C084FC),
    cyan: Color(0xFF94BFC1),
    cyanBg: Color(0x2622D3EE),
    amber: Color(0xFFFBBF24),
    amberBg: Color(0x26FBBF24),
    rose: Color(0xFFDC9FAE),
    roseBg: Color(0x26F472B6),
    isDark: true,
  );

  Color get primary => bronze;
  Color get primarySoft => isDark ? gold : const Color(0xFF79551D);
  Color get actionFill => const Color(0xFF79551D);
  Color get attentionInk => isDark ? coral : const Color(0xFFAC3C26);
  Color get primaryBg =>
      (isDark ? gold : bronze).withValues(alpha: isDark ? 0.16 : 0.11);
  Color get surfaceSubtle => surfaceMuted;
  Color get shadow =>
      isDark ? const Color(0x33000000) : const Color(0x12181615);

  List<BoxShadow> get cardShadow => isDark
      ? const [
          BoxShadow(
            color: Color(0x28000000),
            offset: Offset(0, 4),
            blurRadius: 12,
          ),
        ]
      : const [
          BoxShadow(
            color: Color(0x0D181615),
            offset: Offset(0, 4),
            blurRadius: 14,
          ),
          BoxShadow(
            color: Color(0x06181615),
            offset: Offset(0, 1),
            blurRadius: 3,
          ),
        ];

  List<Color> get richieGradient => const [
    Color(0xFF88642D),
    Color(0xFF554028),
  ];

  List<Color> get safeHeroGradient => const [
    Color(0xFF796038),
    Color(0xFF36312C),
  ];

  List<Color> get alertHeroGradient => const [
    Color(0xFF9C3646),
    Color(0xFF622C39),
  ];

  List<Color> get warmWelcomeGradient => safeHeroGradient;

  List<Color> getBankCardGradient(String label, int index) {
    const finishes = [
      [Color(0xFF685331), Color(0xFF252326)],
      [Color(0xFF51545C), Color(0xFF212228)],
      [Color(0xFF765044), Color(0xFF38292B)],
      [Color(0xFF565045), Color(0xFF292621)],
    ];
    final name = label.trim().toLowerCase();
    if (name.contains('unregistered') || name.contains('unlinked')) {
      return finishes[1];
    }
    final key = name.isEmpty
        ? index
        : name.codeUnits.fold<int>(0, (a, b) => a * 31 + b);
    return finishes[key % finishes.length];
  }

  /// Human-readable category name for everyday banking screens.
  static String friendlyCategoryName(String rawCategory) {
    switch (rawCategory.toLowerCase().trim()) {
      case 'entertainment':
        return 'Entertainment';
      case 'food_dining':
        return 'Food & Dining';
      case 'gas_transport':
        return 'Transport & Fuel';
      case 'grocery_net':
        return 'Online Groceries';
      case 'grocery_pos':
        return 'Groceries';
      case 'health_fitness':
        return 'Health & Fitness';
      case 'home':
        return 'Home & Utilities';
      case 'kids_pets':
        return 'Family & Pets';
      case 'misc_net':
        return 'Online Payments';
      case 'misc_pos':
        return 'General Purchases';
      case 'personal_care':
        return 'Personal Care';
      case 'shopping_net':
        return 'Online Shopping';
      case 'shopping_pos':
        return 'Retail Shopping';
      case 'travel':
        return 'Travel';
      default:
        final words = rawCategory
            .replaceAll('_', ' ')
            .trim()
            .split(RegExp(r'\s+'))
            .where((w) => w.isNotEmpty)
            .map((w) => w[0].toUpperCase() + w.substring(1).toLowerCase())
            .join(' ');
        return words.isEmpty ? 'Other' : words;
    }
  }

  /// Muted chart accents keep categories distinguishable.
  Color getCategoryColor(String category) {
    final cat = category.toLowerCase().trim();
    if (cat.contains('food') || cat.contains('dining')) return tangerine;
    if (cat.contains('grocery')) return emerald;
    if (cat.contains('shop')) return violet;
    if (cat.contains('gas') ||
        cat.contains('transport') ||
        cat.contains('travel')) {
      return cyan;
    }
    if (cat.contains('entertain')) return rose;
    if (cat.contains('health') || cat.contains('fitness')) {
      return coral;
    }
    if (cat.contains('home') || cat.contains('utilities')) return indigo;
    if (cat.contains('kids') || cat.contains('pets')) return amber;
    if (cat.contains('personal')) return rose;
    return isDark ? gold : bronze;
  }

  Color getCategoryBg(String category) {
    final cat = category.toLowerCase().trim();
    if (cat.contains('food') || cat.contains('dining')) return tangerineBg;
    if (cat.contains('grocery')) return riskLowBg;
    if (cat.contains('shop')) return violetBg;
    if (cat.contains('gas') ||
        cat.contains('transport') ||
        cat.contains('travel')) {
      return cyanBg;
    }
    if (cat.contains('entertain')) return roseBg;
    if (cat.contains('health') || cat.contains('fitness')) {
      return coralBg;
    }
    if (cat.contains('home') || cat.contains('utilities')) return indigoBg;
    if (cat.contains('kids') || cat.contains('pets')) return amberBg;
    if (cat.contains('personal')) return roseBg;
    return primaryBg;
  }

  IconData getCategoryIcon(String category) {
    final cat = category.toLowerCase().trim();
    if (cat.contains('food') || cat.contains('dining')) {
      return Icons.restaurant_rounded;
    }
    if (cat.contains('grocery')) return Icons.shopping_basket_rounded;
    if (cat.contains('shop')) return Icons.shopping_bag_rounded;
    if (cat.contains('gas') || cat.contains('transport')) {
      return Icons.directions_car_rounded;
    }
    if (cat.contains('travel')) return Icons.flight_takeoff_rounded;
    if (cat.contains('entertain')) return Icons.movie_rounded;
    if (cat.contains('health') || cat.contains('fitness')) {
      return Icons.favorite_rounded;
    }
    if (cat.contains('home')) return Icons.home_rounded;
    if (cat.contains('kids') || cat.contains('pets')) {
      return Icons.pets_rounded;
    }
    if (cat.contains('personal')) return Icons.spa_rounded;
    return Icons.receipt_long_rounded;
  }

  Color getFactorColor(String factor) {
    switch (factor.toLowerCase()) {
      case 'amount':
        return coral;
      case 'time':
        return amber;
      case 'category':
        return violet;
      case 'velocity':
        return tangerine;
      case 'novelty':
        return rose;
      case 'rarity':
        return indigo;
      case 'location':
        return cyan;
      default:
        return isDark ? gold : bronze;
    }
  }

  Color getFactorBg(String factor) {
    switch (factor.toLowerCase()) {
      case 'amount':
        return coralBg;
      case 'time':
        return amberBg;
      case 'category':
        return violetBg;
      case 'velocity':
        return tangerineBg;
      case 'novelty':
        return roseBg;
      case 'rarity':
        return indigoBg;
      case 'location':
        return cyanBg;
      default:
        return primaryBg;
    }
  }

  static AppColors of(BuildContext context) {
    final ext = Theme.of(context).extension<AppColors>();
    if (ext != null) return ext;
    return Theme.of(context).brightness == Brightness.dark ? dark : light;
  }

  @override
  AppColors copyWith({
    Color? background,
    Color? surface,
    Color? surfaceElevated,
    Color? surfaceMuted,
    Color? border,
    Color? borderSubtle,
    Color? textPrimary,
    Color? textSecondary,
    Color? textMuted,
    Color? bronze,
    Color? gold,
    Color? coral,
    Color? coralBg,
    Color? tangerine,
    Color? tangerineBg,
    Color? emerald,
    Color? emeraldDark,
    Color? riskCritical,
    Color? riskCriticalBg,
    Color? riskHigh,
    Color? riskHighBg,
    Color? riskMedium,
    Color? riskMediumBg,
    Color? riskLow,
    Color? riskLowBg,
    Color? indigo,
    Color? indigoBg,
    Color? violet,
    Color? violetBg,
    Color? cyan,
    Color? cyanBg,
    Color? amber,
    Color? amberBg,
    Color? rose,
    Color? roseBg,
    bool? isDark,
  }) {
    return AppColors(
      background: background ?? this.background,
      surface: surface ?? this.surface,
      surfaceElevated: surfaceElevated ?? this.surfaceElevated,
      surfaceMuted: surfaceMuted ?? this.surfaceMuted,
      border: border ?? this.border,
      borderSubtle: borderSubtle ?? this.borderSubtle,
      textPrimary: textPrimary ?? this.textPrimary,
      textSecondary: textSecondary ?? this.textSecondary,
      textMuted: textMuted ?? this.textMuted,
      bronze: bronze ?? this.bronze,
      gold: gold ?? this.gold,
      coral: coral ?? this.coral,
      coralBg: coralBg ?? this.coralBg,
      tangerine: tangerine ?? this.tangerine,
      tangerineBg: tangerineBg ?? this.tangerineBg,
      emerald: emerald ?? this.emerald,
      emeraldDark: emeraldDark ?? this.emeraldDark,
      riskCritical: riskCritical ?? this.riskCritical,
      riskCriticalBg: riskCriticalBg ?? this.riskCriticalBg,
      riskHigh: riskHigh ?? this.riskHigh,
      riskHighBg: riskHighBg ?? this.riskHighBg,
      riskMedium: riskMedium ?? this.riskMedium,
      riskMediumBg: riskMediumBg ?? this.riskMediumBg,
      riskLow: riskLow ?? this.riskLow,
      riskLowBg: riskLowBg ?? this.riskLowBg,
      indigo: indigo ?? this.indigo,
      indigoBg: indigoBg ?? this.indigoBg,
      violet: violet ?? this.violet,
      violetBg: violetBg ?? this.violetBg,
      cyan: cyan ?? this.cyan,
      cyanBg: cyanBg ?? this.cyanBg,
      amber: amber ?? this.amber,
      amberBg: amberBg ?? this.amberBg,
      rose: rose ?? this.rose,
      roseBg: roseBg ?? this.roseBg,
      isDark: isDark ?? this.isDark,
    );
  }

  @override
  AppColors lerp(ThemeExtension<AppColors>? other, double t) {
    if (other is! AppColors) return this;
    return AppColors(
      background: Color.lerp(background, other.background, t)!,
      surface: Color.lerp(surface, other.surface, t)!,
      surfaceElevated: Color.lerp(surfaceElevated, other.surfaceElevated, t)!,
      surfaceMuted: Color.lerp(surfaceMuted, other.surfaceMuted, t)!,
      border: Color.lerp(border, other.border, t)!,
      borderSubtle: Color.lerp(borderSubtle, other.borderSubtle, t)!,
      textPrimary: Color.lerp(textPrimary, other.textPrimary, t)!,
      textSecondary: Color.lerp(textSecondary, other.textSecondary, t)!,
      textMuted: Color.lerp(textMuted, other.textMuted, t)!,
      bronze: Color.lerp(bronze, other.bronze, t)!,
      gold: Color.lerp(gold, other.gold, t)!,
      coral: Color.lerp(coral, other.coral, t)!,
      coralBg: Color.lerp(coralBg, other.coralBg, t)!,
      tangerine: Color.lerp(tangerine, other.tangerine, t)!,
      tangerineBg: Color.lerp(tangerineBg, other.tangerineBg, t)!,
      emerald: Color.lerp(emerald, other.emerald, t)!,
      emeraldDark: Color.lerp(emeraldDark, other.emeraldDark, t)!,
      riskCritical: Color.lerp(riskCritical, other.riskCritical, t)!,
      riskCriticalBg: Color.lerp(riskCriticalBg, other.riskCriticalBg, t)!,
      riskHigh: Color.lerp(riskHigh, other.riskHigh, t)!,
      riskHighBg: Color.lerp(riskHighBg, other.riskHighBg, t)!,
      riskMedium: Color.lerp(riskMedium, other.riskMedium, t)!,
      riskMediumBg: Color.lerp(riskMediumBg, other.riskMediumBg, t)!,
      riskLow: Color.lerp(riskLow, other.riskLow, t)!,
      riskLowBg: Color.lerp(riskLowBg, other.riskLowBg, t)!,
      indigo: Color.lerp(indigo, other.indigo, t)!,
      indigoBg: Color.lerp(indigoBg, other.indigoBg, t)!,
      violet: Color.lerp(violet, other.violet, t)!,
      violetBg: Color.lerp(violetBg, other.violetBg, t)!,
      cyan: Color.lerp(cyan, other.cyan, t)!,
      cyanBg: Color.lerp(cyanBg, other.cyanBg, t)!,
      amber: Color.lerp(amber, other.amber, t)!,
      amberBg: Color.lerp(amberBg, other.amberBg, t)!,
      rose: Color.lerp(rose, other.rose, t)!,
      roseBg: Color.lerp(roseBg, other.roseBg, t)!,
      isDark: t < 0.5 ? isDark : other.isDark,
    );
  }
}

class AppTheme {
  // Legacy constants preserved for backwards compatibility
  static const Color navyDark = Color(0xFF111113);
  static const Color navyMedium = Color(0xFF1C1C1F);
  static const Color navyLight = Color(0xFF383638);

  static const Color bronze = Color(0xFF805D22);
  static const Color gold = Color(0xFF977032);
  static const Color coral = Color(0xFFFF6B4A);
  static const Color emerald = Color(0xFF10B981);
  static const Color emeraldDark = Color(0xFF059669);

  static const Color backgroundLight = Color(0xFFF8F5EE);
  static const Color surfaceCard = Color(0xFFFFFFFF);
  static const Color surfaceMuted = Color(0xFFF3EFEA);
  static const Color borderLight = Color(0xFFE7E1D8);
  static const Color borderSubtle = Color(0xFFF2EDE6);
  static const Color textPrimary = Color(0xFF211F1C);
  static const Color textSecondary = Color(0xFF57534E);
  static const Color textMuted = Color(0xFF78716C);

  static const Color riskCritical = Color(0xFFEF4444);
  static const Color riskCriticalBg = Color(0xFFFEF2F2);
  static const Color riskHigh = Color(0xFFF97316);
  static const Color riskHighBg = Color(0xFFFFF4ED);
  static const Color riskMedium = Color(0xFFF59E0B);
  static const Color riskMediumBg = Color(0xFFFFFBEB);
  static const Color riskLow = Color(0xFF10B981);
  static const Color riskLowBg = Color(0xFFECFDF5);

  static const Color statusOpen = Color(0xFFEF4444);
  static const Color statusInReview = Color(0xFFF59E0B);
  static const Color statusResolved = Color(0xFF10B981);

  static AppColors colorsOf(BuildContext context) => AppColors.of(context);

  static const List<FontFeature> tabularFigures = [
    FontFeature.tabularFigures(),
  ];

  static ThemeData get lightTheme => _buildTheme(AppColors.light);
  static ThemeData get darkTheme => _buildTheme(AppColors.dark);

  static ThemeData _buildTheme(AppColors colors) {
    final isDark = colors.isDark;
    final activeBrand = colors.primarySoft;
    final colorScheme = isDark
        ? ColorScheme.dark(
            primary: colors.primarySoft,
            onPrimary: colors.isDark ? colors.background : Colors.white,
            secondary: colors.bronze,
            onSecondary: Colors.white,
            tertiary: colors.gold,
            error: colors.riskCritical,
            onError: Colors.white,
            surface: colors.surface,
            onSurface: colors.textPrimary,
            surfaceContainerHighest: colors.surfaceMuted,
            outline: colors.border,
            outlineVariant: colors.borderSubtle,
          )
        : ColorScheme.light(
            primary: colors.primarySoft,
            onPrimary: colors.isDark ? colors.background : Colors.white,
            secondary: colors.bronze,
            onSecondary: Colors.white,
            tertiary: colors.gold,
            error: colors.riskCritical,
            onError: Colors.white,
            surface: colors.surface,
            onSurface: colors.textPrimary,
            surfaceContainerHighest: colors.surfaceMuted,
            outline: colors.border,
            outlineVariant: colors.borderSubtle,
          );

    return ThemeData(
      useMaterial3: true,
      brightness: isDark ? Brightness.dark : Brightness.light,
      fontFamily: 'Inter',
      scaffoldBackgroundColor: colors.background,
      pageTransitionsTheme: const PageTransitionsTheme(
        builders: {
          TargetPlatform.android: CupertinoPageTransitionsBuilder(),
          TargetPlatform.iOS: CupertinoPageTransitionsBuilder(),
          TargetPlatform.windows: CupertinoPageTransitionsBuilder(),
          TargetPlatform.macOS: CupertinoPageTransitionsBuilder(),
          TargetPlatform.linux: CupertinoPageTransitionsBuilder(),
        },
      ),
      colorScheme: colorScheme,
      extensions: [colors],
      appBarTheme: AppBarTheme(
        backgroundColor: colors.background,
        elevation: 0,
        scrolledUnderElevation: 0.5,
        surfaceTintColor: Colors.transparent,
        centerTitle: false,
        titleSpacing: 16,
        titleTextStyle: TextStyle(
          fontFamily: 'Inter',
          color: colors.textPrimary,
          fontSize: 20,
          fontWeight: FontWeight.w700,
          letterSpacing: -0.4,
        ),
        iconTheme: IconThemeData(color: colors.textPrimary, size: 22),
      ),
      cardTheme: CardThemeData(
        color: colors.surface,
        elevation: 0,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(18),
          side: BorderSide(color: colors.border, width: 1),
        ),
        margin: EdgeInsets.zero,
      ),
      dialogTheme: DialogThemeData(
        backgroundColor: colors.surface,
        surfaceTintColor: Colors.transparent,
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(22),
          side: BorderSide(color: colors.border),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        fillColor: isDark ? colors.surfaceMuted : colors.surface,
        contentPadding: const EdgeInsets.symmetric(
          horizontal: 15,
          vertical: 14,
        ),
        border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: colors.border, width: 1),
        ),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: colors.border, width: 1),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: activeBrand, width: 1.6),
        ),
        errorBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(14),
          borderSide: BorderSide(color: colors.riskCritical, width: 1.2),
        ),
        hintStyle: TextStyle(color: colors.textMuted, fontSize: 13.5),
        labelStyle: TextStyle(color: colors.textSecondary, fontSize: 13.5),
      ),
      elevatedButtonTheme: ElevatedButtonThemeData(
        style: ElevatedButton.styleFrom(
          backgroundColor: colors.actionFill,
          foregroundColor: Colors.white,
          elevation: 0,
          minimumSize: const Size(0, 48),
          padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 13),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
          ),
          textStyle: const TextStyle(
            fontFamily: 'Inter',
            fontWeight: FontWeight.w600,
            fontSize: 14.5,
            letterSpacing: -0.1,
          ),
        ),
      ),
      filledButtonTheme: FilledButtonThemeData(
        style: FilledButton.styleFrom(
          backgroundColor: colors.actionFill,
          foregroundColor: Colors.white,
          elevation: 0,
          minimumSize: const Size(0, 48),
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 12),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
          ),
          textStyle: const TextStyle(
            fontFamily: 'Inter',
            fontWeight: FontWeight.w600,
            fontSize: 13.5,
          ),
        ),
      ),
      outlinedButtonTheme: OutlinedButtonThemeData(
        style: OutlinedButton.styleFrom(
          foregroundColor: colors.textPrimary,
          side: BorderSide(color: colors.border, width: 1),
          minimumSize: const Size(0, 48),
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
          ),
          textStyle: const TextStyle(
            fontFamily: 'Inter',
            fontWeight: FontWeight.w600,
            fontSize: 13.5,
          ),
        ),
      ),
      chipTheme: ChipThemeData(
        backgroundColor: colors.surfaceMuted,
        selectedColor: activeBrand.withValues(alpha: isDark ? 0.22 : 0.14),
        side: BorderSide(color: colors.border),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
      ),
      dividerTheme: DividerThemeData(
        color: colors.borderSubtle,
        thickness: 0.9,
        space: 1,
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: colors.surface,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
        height: 68,
        indicatorColor: activeBrand.withValues(alpha: isDark ? 0.18 : 0.14),
        labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
        labelTextStyle: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) {
            return TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.w700,
              color: activeBrand,
              letterSpacing: -0.1,
            );
          }
          return TextStyle(
            fontSize: 11.5,
            fontWeight: FontWeight.w500,
            color: colors.textMuted,
            letterSpacing: -0.1,
          );
        }),
        iconTheme: WidgetStateProperty.resolveWith((states) {
          if (states.contains(WidgetState.selected)) {
            return IconThemeData(color: activeBrand, size: 23);
          }
          return IconThemeData(color: colors.textMuted, size: 22);
        }),
      ),
    );
  }
}
