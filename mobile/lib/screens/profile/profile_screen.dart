import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:provider/provider.dart';

import '../../config/app_theme.dart';
import '../../providers/auth_provider.dart';
import '../../providers/currency_provider.dart';
import '../../providers/theme_provider.dart';
import '../../services/api_client.dart';
import '../../services/currency_service.dart';
import 'privacy_screen.dart';

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});

  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  final ImagePicker _picker = ImagePicker();
  bool _isAvatarUploading = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      context.read<AuthProvider>().refreshProfile();
    });
  }

  Future<void> _pickAndUploadImage(ImageSource source) async {
    try {
      final picked = await _picker.pickImage(
        source: source,
        maxWidth: 800,
        maxHeight: 800,
        imageQuality: 85,
      );
      if (picked == null || !mounted) return;

      setState(() => _isAvatarUploading = true);
      final success = await context.read<AuthProvider>().uploadAvatar(
        picked.path,
      );
      if (!mounted) return;
      setState(() => _isAvatarUploading = false);

      if (success) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Profile photo updated'),
            duration: Duration(seconds: 2),
          ),
        );
      } else {
        final err =
            context.read<AuthProvider>().errorMessage ??
            'Failed to upload photo';
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(err)));
      }
    } catch (e) {
      if (!mounted) return;
      setState(() => _isAvatarUploading = false);
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Error selecting image: $e')));
    }
  }

  Future<void> _deleteAvatar() async {
    setState(() => _isAvatarUploading = true);
    final success = await context.read<AuthProvider>().deleteAvatar();
    if (!mounted) return;
    setState(() => _isAvatarUploading = false);

    if (success) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Profile photo removed'),
          duration: Duration(seconds: 2),
        ),
      );
    }
  }

  void _showAvatarOptionsSheet(AppColors colors, bool hasAvatar) {
    showModalBottomSheet(
      context: context,
      backgroundColor: colors.surface,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.symmetric(vertical: 16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Container(
                width: 38,
                height: 4,
                margin: const EdgeInsets.only(bottom: 14),
                decoration: BoxDecoration(
                  color: colors.border,
                  borderRadius: BorderRadius.circular(2),
                ),
              ),
              Text(
                'Profile Photo',
                style: TextStyle(
                  fontSize: 16.5,
                  fontWeight: FontWeight.w700,
                  color: colors.textPrimary,
                ),
              ),
              const SizedBox(height: 10),
              ListTile(
                leading: _buildIconBadge(
                  icon: Icons.photo_library_outlined,
                  iconColor: colors.primarySoft,
                  bgColor: colors.primaryBg,
                ),
                title: Text(
                  'Choose from gallery',
                  style: TextStyle(color: colors.textPrimary),
                ),
                onTap: () {
                  Navigator.pop(ctx);
                  _pickAndUploadImage(ImageSource.gallery);
                },
              ),
              ListTile(
                leading: _buildIconBadge(
                  icon: Icons.camera_alt_outlined,
                  iconColor: colors.primarySoft,
                  bgColor: colors.primaryBg,
                ),
                title: Text(
                  'Take a photo',
                  style: TextStyle(color: colors.textPrimary),
                ),
                onTap: () {
                  Navigator.pop(ctx);
                  _pickAndUploadImage(ImageSource.camera);
                },
              ),
              if (hasAvatar) ...[
                Divider(height: 1, color: colors.borderSubtle),
                ListTile(
                  leading: _buildIconBadge(
                    icon: Icons.delete_outline_rounded,
                    iconColor: colors.riskCritical,
                    bgColor: colors.riskCriticalBg,
                  ),
                  title: Text(
                    'Remove photo',
                    style: TextStyle(color: colors.riskCritical),
                  ),
                  onTap: () {
                    Navigator.pop(ctx);
                    _deleteAvatar();
                  },
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final authProvider = context.watch<AuthProvider>();
    final themeProvider = context.watch<ThemeProvider>();
    final user = authProvider.user;

    final isEffectiveDark = themeProvider.isEffectiveDark(context);
    final hasAvatar =
        user?.avatarUrl != null && user!.avatarUrl!.trim().isNotEmpty;
    return Scaffold(
      backgroundColor: colors.background,
      appBar: AppBar(title: const Text('Account & Settings')),
      body: Align(
        alignment: Alignment.topCenter,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 560),
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Material(
                  color: colors.surface,
                  borderRadius: BorderRadius.circular(22),
                  clipBehavior: Clip.antiAlias,
                  child: Ink(
                    decoration: BoxDecoration(
                      gradient: LinearGradient(colors: colors.safeHeroGradient),
                    ),
                    child: InkWell(
                      onTap: () => Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) => const _AccountSettingsScreen(),
                        ),
                      ),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 16,
                          vertical: 20,
                        ),
                        child: Row(
                          children: [
                            Tooltip(
                              message: 'Change profile photo',
                              child: GestureDetector(
                                onTap: _isAvatarUploading
                                    ? null
                                    : () => _showAvatarOptionsSheet(
                                        colors,
                                        hasAvatar,
                                      ),
                                child: Stack(
                                  alignment: Alignment.bottomRight,
                                  children: [
                                    Container(
                                      padding: const EdgeInsets.all(3),
                                      decoration: BoxDecoration(
                                        shape: BoxShape.circle,
                                        gradient: LinearGradient(
                                          colors: colors.richieGradient,
                                        ),
                                      ),
                                      child: Container(
                                        width: 60,
                                        height: 60,
                                        decoration: BoxDecoration(
                                          shape: BoxShape.circle,
                                          color: colors.surface,
                                        ),
                                        child: ClipOval(
                                          child: _isAvatarUploading
                                              ? Center(
                                                  child: SizedBox(
                                                    width: 24,
                                                    height: 24,
                                                    child:
                                                        CircularProgressIndicator(
                                                          strokeWidth: 2.2,
                                                          color: colors
                                                              .primarySoft,
                                                        ),
                                                  ),
                                                )
                                              : hasAvatar
                                              ? Image.network(
                                                  user.avatarUrl!,
                                                  headers: ApiClient
                                                      .instance
                                                      .authHeaders,
                                                  width: 60,
                                                  height: 60,
                                                  fit: BoxFit.cover,
                                                  errorBuilder: (_, _, _) =>
                                                      Center(
                                                        child: Text(
                                                          user
                                                                  .visibleName
                                                                  .isNotEmpty
                                                              ? user
                                                                    .visibleName
                                                                    .characters
                                                                    .first
                                                                    .toUpperCase()
                                                              : 'U',
                                                          style: TextStyle(
                                                            color: colors
                                                                .textPrimary,
                                                            fontSize: 28,
                                                            fontWeight:
                                                                FontWeight.w800,
                                                          ),
                                                        ),
                                                      ),
                                                )
                                              : Center(
                                                  child: Text(
                                                    (user
                                                                ?.visibleName
                                                                .isNotEmpty ==
                                                            true)
                                                        ? user!
                                                              .visibleName
                                                              .characters
                                                              .first
                                                              .toUpperCase()
                                                        : 'U',
                                                    style: TextStyle(
                                                      color: colors.primarySoft,
                                                      fontSize: 28,
                                                      fontWeight:
                                                          FontWeight.w800,
                                                    ),
                                                  ),
                                                ),
                                        ),
                                      ),
                                    ),
                                    Container(
                                      width: 28,
                                      height: 28,
                                      decoration: BoxDecoration(
                                        color: Colors.white,
                                        shape: BoxShape.circle,
                                        boxShadow: colors.cardShadow,
                                      ),
                                      child: Icon(
                                        Icons.camera_alt_rounded,
                                        size: 14,
                                        color: colors.bronze,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                            const SizedBox(width: 14),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(
                                    user?.visibleName ?? 'Account',
                                    maxLines: 1,
                                    overflow: TextOverflow.ellipsis,
                                    style: const TextStyle(
                                      color: Colors.white,
                                      fontSize: 19,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                  if (user != null && user.email.isNotEmpty)
                                    Text(
                                      user.email,
                                      maxLines: 1,
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontSize: 13,
                                      ),
                                    ),
                                  const SizedBox(height: 8),
                                  const Text(
                                    'Manage account',
                                    style: TextStyle(
                                      color: Color(0xFFFFE4AB),
                                      fontSize: 13,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                            const Icon(
                              Icons.chevron_right_rounded,
                              color: Colors.white,
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 14),

                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: colors.surface,
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: colors.border),
                    boxShadow: colors.cardShadow,
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          _buildIconBadge(
                            icon: Icons.palette_outlined,
                            iconColor: colors.primarySoft,
                            bgColor: colors.primaryBg,
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Themes',
                                  style: TextStyle(
                                    color: colors.textPrimary,
                                    fontSize: 15,
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  themeProvider.themeMode == ThemeMode.system
                                      ? 'Device setting · ${isEffectiveDark ? "Dark" : "Light"}'
                                      : isEffectiveDark
                                      ? 'Dark mode'
                                      : 'Light mode',
                                  style: TextStyle(
                                    fontSize: 12.5,
                                    color: colors.textMuted,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 14),
                      SegmentedButton<ThemeMode>(
                        showSelectedIcon: false,
                        segments: const [
                          ButtonSegment(
                            value: ThemeMode.system,
                            icon: Icon(
                              Icons.brightness_auto_outlined,
                              size: 16,
                            ),
                            label: FittedBox(
                              fit: BoxFit.scaleDown,
                              child: Text('System', maxLines: 1),
                            ),
                          ),
                          ButtonSegment(
                            value: ThemeMode.light,
                            icon: Icon(Icons.light_mode_outlined, size: 16),
                            label: FittedBox(
                              fit: BoxFit.scaleDown,
                              child: Text('Light', maxLines: 1),
                            ),
                          ),
                          ButtonSegment(
                            value: ThemeMode.dark,
                            icon: Icon(Icons.dark_mode_outlined, size: 16),
                            label: FittedBox(
                              fit: BoxFit.scaleDown,
                              child: Text('Dark', maxLines: 1),
                            ),
                          ),
                        ],
                        selected: {themeProvider.themeMode},
                        onSelectionChanged: (Set<ThemeMode> newSelection) {
                          themeProvider.setThemeMode(newSelection.first);
                        },
                        style: ButtonStyle(
                          padding: WidgetStateProperty.all(
                            const EdgeInsets.symmetric(horizontal: 6),
                          ),
                          textStyle: WidgetStateProperty.all(
                            const TextStyle(
                              fontSize: 12.5,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 14),

                for (final entry in const [
                  (
                    Icons.privacy_tip_outlined,
                    'Privacy',
                    PaymentDetectionScreen(),
                  ),
                  (
                    Icons.policy_outlined,
                    'Privacy Policy',
                    PrivacyPolicyScreen(),
                  ),
                ])
                  Card(
                    margin: const EdgeInsets.only(bottom: 14),
                    color: colors.surface,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(20),
                      side: BorderSide(color: colors.border),
                    ),
                    clipBehavior: Clip.antiAlias,
                    child: ListTile(
                      contentPadding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 6,
                      ),
                      leading: _buildIconBadge(
                        icon: entry.$1,
                        iconColor: colors.primarySoft,
                        bgColor: colors.primaryBg,
                      ),
                      title: Text(
                        entry.$2,
                        style: const TextStyle(
                          fontSize: 15,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      trailing: const Icon(Icons.chevron_right_rounded),
                      onTap: () => Navigator.of(
                        context,
                      ).push(MaterialPageRoute<void>(builder: (_) => entry.$3)),
                    ),
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _AccountSettingsScreen extends StatefulWidget {
  const _AccountSettingsScreen();
  @override
  State<_AccountSettingsScreen> createState() => _AccountSettingsScreenState();
}

class _AccountSettingsScreenState extends State<_AccountSettingsScreen> {
  bool _showRegionOptions = false;

  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    final currencyProvider = context.watch<CurrencyProvider>();
    final user = context.watch<AuthProvider>().user;
    final activeRegion = currencyProvider.activeRegionInfo;
    final activeCurr = currencyProvider.activeCurrencyInfo;

    return Scaffold(
      backgroundColor: colors.background,
      appBar: AppBar(title: const Text('Manage account')),
      body: Align(
        alignment: Alignment.topCenter,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 560),
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Card(
                  margin: const EdgeInsets.only(bottom: 14),
                  color: colors.surface,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(20),
                    side: BorderSide(color: colors.border),
                  ),
                  child: ListTile(
                    leading: _buildIconBadge(
                      icon: Icons.person_outline_rounded,
                      iconColor: colors.primarySoft,
                      bgColor: colors.primaryBg,
                    ),
                    title: const Text(
                      'Display Name',
                      style: TextStyle(fontWeight: FontWeight.w600),
                    ),
                    subtitle: Text(
                      user?.visibleName ?? 'Use username',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                    trailing: const Icon(Icons.edit_outlined),
                    onTap: user == null
                        ? null
                        : () => showDialog<void>(
                            context: context,
                            barrierDismissible: false,
                            builder: (_) => _DisplayNameDialog(
                              initial: user.displayName,
                              username: user.username,
                            ),
                          ),
                  ),
                ),
                // Currency & Region Settings
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: colors.surface,
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: colors.border),
                    boxShadow: colors.cardShadow,
                  ),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Row(
                        children: [
                          _buildIconBadge(
                            icon: Icons.currency_exchange_rounded,
                            iconColor: colors.primarySoft,
                            bgColor: colors.primaryBg,
                          ),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  'Currency & Region',
                                  style: TextStyle(
                                    color: colors.textPrimary,
                                    fontSize: 15,
                                    fontWeight: FontWeight.w700,
                                  ),
                                ),
                                const SizedBox(height: 2),
                                Text(
                                  '${activeRegion.flagEmoji} ${activeRegion.name} (${activeCurr.symbol} ${currencyProvider.activeCurrency}) · ${currencyProvider.isAutoMode ? 'Auto-detected' : 'Manual'}',
                                  style: TextStyle(
                                    color: colors.textSecondary,
                                    fontSize: 12.5,
                                  ),
                                ),
                              ],
                            ),
                          ),
                          TextButton(
                            onPressed: () => setState(
                              () => _showRegionOptions = !_showRegionOptions,
                            ),
                            child: Text(_showRegionOptions ? 'Done' : 'Change'),
                          ),
                        ],
                      ),

                      if (_showRegionOptions) ...[
                        const SizedBox(height: 10),
                        Divider(color: colors.borderSubtle, height: 1),
                        const SizedBox(height: 12),
                        Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: [
                            ChoiceChip(
                              label: Text(
                                'Auto (${currencyProvider.detectedCurrency})',
                                style: const TextStyle(fontSize: 12),
                              ),
                              selected: currencyProvider.isAutoMode,
                              onSelected: (_) => currencyProvider.setAutoMode(),
                            ),
                            ...CurrencyService.supportedRegions.map((region) {
                              final isSelected =
                                  !currencyProvider.isAutoMode &&
                                  currencyProvider.activeRegionCode ==
                                      region.countryCode;
                              final curr = CurrencyService
                                  .supportedCurrencies[region.currencyCode];
                              return ChoiceChip(
                                label: Text(
                                  '${region.flagEmoji} ${region.name} (${curr?.symbol ?? region.currencyCode})',
                                  style: const TextStyle(fontSize: 12),
                                ),
                                selected: isSelected,
                                onSelected: (_) => currencyProvider
                                    .selectRegion(region.countryCode),
                              );
                            }),
                          ],
                        ),
                      ],

                      const SizedBox(height: 12),
                      Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 8,
                        ),
                        decoration: BoxDecoration(
                          color: colors.surfaceMuted,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Text(
                                currencyProvider.isConvertedFromUsd
                                    ? '1 USD = ${currencyProvider.activeRateFromUsd.toStringAsFixed(2)} ${currencyProvider.activeCurrency}'
                                          '${currencyProvider.ratesLastUpdated != null ? " · Updated ${currencyProvider.ratesLastUpdated}" : ""}'
                                    : 'Display currency matches USD base',
                                style: TextStyle(
                                  fontSize: 12,
                                  color: colors.textSecondary,
                                  fontFeatures: AppTheme.tabularFigures,
                                ),
                              ),
                            ),
                            IconButton(
                              icon: currencyProvider.isSyncingRates
                                  ? SizedBox(
                                      width: 14,
                                      height: 14,
                                      child: CircularProgressIndicator(
                                        strokeWidth: 2,
                                        color: colors.primarySoft,
                                      ),
                                    )
                                  : Icon(
                                      Icons.sync_rounded,
                                      size: 17,
                                      color: colors.primarySoft,
                                    ),
                              tooltip: 'Refresh rates',
                              constraints: const BoxConstraints(
                                minWidth: 32,
                                minHeight: 32,
                              ),
                              padding: EdgeInsets.zero,
                              onPressed: currencyProvider.isSyncingRates
                                  ? null
                                  : () =>
                                        currencyProvider.syncRatesFromBackend(),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 14),

                // Account Security
                Container(
                  decoration: BoxDecoration(
                    color: colors.surface,
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: colors.border),
                    boxShadow: colors.cardShadow,
                  ),
                  child: Material(
                    color: Colors.transparent,
                    borderRadius: BorderRadius.circular(20),
                    clipBehavior: Clip.antiAlias,
                    child: Column(
                      children: [
                        ListTile(
                          leading: _buildIconBadge(
                            icon: Icons.lock_reset_rounded,
                            iconColor: colors.primarySoft,
                            bgColor: colors.primaryBg,
                          ),
                          title: const Text(
                            'Change Password',
                            style: TextStyle(
                              fontSize: 14.5,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                          subtitle: const Text(
                            'Choose a new password',
                            style: TextStyle(fontSize: 12),
                          ),
                          trailing: const Icon(
                            Icons.chevron_right_rounded,
                            size: 20,
                          ),
                          onTap: () => _showChangePasswordDialog(context),
                        ),
                        Divider(height: 1, color: colors.borderSubtle),
                        ListTile(
                          leading: _buildIconBadge(
                            icon: Icons.delete_forever_rounded,
                            iconColor: colors.riskCritical,
                            bgColor: colors.riskCriticalBg,
                          ),
                          title: Text(
                            'Delete Account',
                            style: TextStyle(
                              color: colors.riskCritical,
                              fontSize: 14.5,
                              fontWeight: FontWeight.w600,
                            ),
                          ),
                          subtitle: const Text(
                            'Permanently erase account, cards, and data',
                            style: TextStyle(fontSize: 12),
                          ),
                          trailing: Icon(
                            Icons.chevron_right_rounded,
                            size: 20,
                            color: colors.riskCritical,
                          ),
                          onTap: () => _showDeleteAccountDialog(
                            context,
                            colors.riskCritical,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),

                const SizedBox(height: 14),

                // Sign Out
                Container(
                  decoration: BoxDecoration(
                    color: colors.surface,
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: colors.border),
                    boxShadow: colors.cardShadow,
                  ),
                  child: Material(
                    color: Colors.transparent,
                    borderRadius: BorderRadius.circular(20),
                    clipBehavior: Clip.antiAlias,
                    child: ListTile(
                      leading: _buildIconBadge(
                        icon: Icons.logout_rounded,
                        iconColor: colors.riskCritical,
                        bgColor: colors.riskCriticalBg,
                      ),
                      title: Text(
                        'Sign Out',
                        style: TextStyle(
                          color: colors.riskCritical,
                          fontSize: 14.5,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      onTap: () async {
                        final confirm = await showDialog<bool>(
                          context: context,
                          builder: (ctx) => AlertDialog(
                            title: const Text('Sign Out'),
                            content: const Text(
                              'Are you sure you want to sign out of FraudLens?',
                            ),
                            actions: [
                              TextButton(
                                onPressed: () => Navigator.pop(ctx, false),
                                child: const Text('Cancel'),
                              ),
                              ElevatedButton(
                                onPressed: () => Navigator.pop(ctx, true),
                                style: ElevatedButton.styleFrom(
                                  backgroundColor: colors.riskCritical,
                                  foregroundColor: Colors.white,
                                ),
                                child: const Text('Sign Out'),
                              ),
                            ],
                          ),
                        );

                        if (confirm == true && context.mounted) {
                          await context.read<AuthProvider>().logout();
                          if (context.mounted && Navigator.canPop(context)) {
                            Navigator.popUntil(
                              context,
                              (route) => route.isFirst,
                            );
                          }
                        }
                      },
                    ),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _showChangePasswordDialog(BuildContext context) async {
    final currentCtrl = TextEditingController();
    final newCtrl = TextEditingController();
    final confirmCtrl = TextEditingController();
    String? errorMsg;
    var submitting = false;

    final updated = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: const Text('Change Password'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(
                  controller: currentCtrl,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: 'Current password',
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: newCtrl,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: 'New password (min 8 chars)',
                  ),
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: confirmCtrl,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: 'Confirm new password',
                  ),
                ),
                if (errorMsg != null) ...[
                  const SizedBox(height: 12),
                  Text(
                    errorMsg!,
                    style: TextStyle(
                      color: Theme.of(ctx).colorScheme.error,
                      fontSize: 12.5,
                    ),
                  ),
                ],
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: submitting ? null : () => Navigator.pop(ctx, false),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: submitting
                  ? null
                  : () async {
                      final cur = currentCtrl.text;
                      final next = newCtrl.text;
                      final confirm = confirmCtrl.text;
                      if (cur.isEmpty || next.length < 8) {
                        setDialogState(
                          () => errorMsg = 'Enter your current password and at least 8 characters.',
                        );
                        return;
                      }
                      if (next != confirm) {
                        setDialogState(
                          () => errorMsg = 'New passwords do not match.',
                        );
                        return;
                      }
                      setDialogState(() {
                        submitting = true;
                        errorMsg = null;
                      });
                      final auth = context.read<AuthProvider>();
                      final ok = await auth.changePassword(
                        currentPassword: cur,
                        newPassword: next,
                      );
                      if (!ctx.mounted) return;
                      if (ok) {
                        Navigator.pop(ctx, true);
                      } else {
                        setDialogState(() {
                          submitting = false;
                          errorMsg =
                              auth.errorMessage ?? 'Failed to change password.';
                        });
                      }
                    },
              child: Text(submitting ? 'Saving...' : 'Update'),
            ),
          ],
        ),
      ),
    );

    currentCtrl.dispose();
    newCtrl.dispose();
    confirmCtrl.dispose();

    if (updated == true && context.mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Password updated and session refreshed.'),
        ),
      );
    }
  }

  Future<void> _showDeleteAccountDialog(
    BuildContext context,
    Color dangerColor,
  ) async {
    final passwordCtrl = TextEditingController();
    String? errorMsg;
    var submitting = false;

    final deleted = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialogState) => AlertDialog(
          title: const Text('Delete Account'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'This permanently deletes your account, cards, transactions, alerts, and personal fraud models. Enter your password to confirm.',
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: passwordCtrl,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: 'Account password',
                  ),
                ),
                if (errorMsg != null) ...[
                  const SizedBox(height: 12),
                  Text(
                    errorMsg!,
                    style: TextStyle(color: dangerColor, fontSize: 12.5),
                  ),
                ],
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: submitting ? null : () => Navigator.pop(ctx, false),
              child: const Text('Cancel'),
            ),
            ElevatedButton(
              onPressed: submitting
                  ? null
                  : () async {
                      final pwd = passwordCtrl.text;
                      if (pwd.isEmpty) {
                        setDialogState(
                          () => errorMsg = 'Enter your password to confirm.',
                        );
                        return;
                      }
                      setDialogState(() {
                        submitting = true;
                        errorMsg = null;
                      });
                      final auth = context.read<AuthProvider>();
                      final ok = await auth.deleteAccount(password: pwd);
                      if (!ctx.mounted) return;
                      if (ok) {
                        Navigator.pop(ctx, true);
                      } else {
                        setDialogState(() {
                          submitting = false;
                          errorMsg =
                              auth.errorMessage ?? 'Failed to delete account.';
                        });
                      }
                    },
              style: ElevatedButton.styleFrom(
                backgroundColor: dangerColor,
                foregroundColor: Colors.white,
              ),
              child: Text(submitting ? 'Deleting...' : 'Delete Permanently'),
            ),
          ],
        ),
      ),
    );

    passwordCtrl.dispose();

    if (deleted == true && context.mounted && Navigator.canPop(context)) {
      Navigator.popUntil(context, (route) => route.isFirst);
    }
  }
}

Widget _buildIconBadge({
  required IconData icon,
  required Color iconColor,
  required Color bgColor,
  double size = 36,
}) {
  return Container(
    width: size,
    height: size,
    decoration: BoxDecoration(
      color: bgColor,
      borderRadius: BorderRadius.circular(11),
    ),
    child: Icon(icon, size: size * 0.52, color: iconColor),
  );
}

class _DisplayNameDialog extends StatefulWidget {
  const _DisplayNameDialog({required this.initial, required this.username});
  final String initial;
  final String username;
  @override
  State<_DisplayNameDialog> createState() => _DisplayNameDialogState();
}

class _DisplayNameDialogState extends State<_DisplayNameDialog> {
  late final controller = TextEditingController(text: widget.initial);
  bool saving = false;
  String? error;
  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  Future<void> save() async {
    if (saving) return;
    final name = controller.text.trim();
    if (name.runes.length > 40) {
      setState(() => error = 'Use 40 characters or fewer.');
      return;
    }
    setState(() {
      saving = true;
      error = null;
    });
    try {
      await context.read<AuthProvider>().updateDisplayName(name);
      if (mounted) Navigator.pop(context);
    } catch (e) {
      if (mounted)
        setState(() {
          saving = false;
          error = e is ApiException && e.statusCode == 405
              ? 'This server needs an update before it can save display names.'
              : 'Could not save your name. Please try again.';
        });
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !saving,
    child: AlertDialog(
      scrollable: true,
      title: const Text('Display Name'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Your sign-in username stays the same. Leave this blank to show ${widget.username} again.',
          ),
          const SizedBox(height: 16),
          TextField(
            controller: controller,
            autofocus: true,
            enabled: !saving,
            maxLength: 40,
            textCapitalization: TextCapitalization.words,
            textInputAction: TextInputAction.done,
            onSubmitted: (_) => save(),
            decoration: InputDecoration(
              labelText: 'Name to display',
              hintText: widget.username,
              errorText: error,
              errorMaxLines: 4,
            ),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: saving ? null : () => Navigator.pop(context),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: saving ? null : save,
          child: Text(saving ? 'Saving...' : 'Save'),
        ),
      ],
    ),
  );
}
