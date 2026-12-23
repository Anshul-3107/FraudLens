import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../config/app_theme.dart';
import '../../providers/auth_provider.dart';
import '../../services/notification_listener_service.dart';

class FirstLoginGate extends StatelessWidget {
  const FirstLoginGate({super.key, required this.userId, required this.child});
  final int userId;
  final Widget child;

  @override
  Widget build(BuildContext context) => _Acknowledgement(
    key: ValueKey(userId),
    preference: 'fraudlens.safety.v1.$userId',
    child: child,
  );
}

class _Acknowledgement extends StatefulWidget {
  const _Acknowledgement({
    super.key,
    required this.preference,
    required this.child,
  });
  final String preference;
  final Widget child;
  @override
  State<_Acknowledgement> createState() => _AcknowledgementState();
}

class _AcknowledgementState extends State<_Acknowledgement> {
  bool? acknowledged;
  bool saving = false;

  @override
  void initState() {
    super.initState();
    _read();
  }

  Future<void> _read() async {
    var seen = false;
    try {
      final prefs = await SharedPreferences.getInstance();
      seen = prefs.getBool(widget.preference) ?? false;
    } catch (_) {
      // Show the notice if local storage is unavailable.
    }
    if (mounted) setState(() => acknowledged = seen);
  }

  Future<void> _continue() async {
    if (saving) return;
    setState(() => saving = true);
    var saved = false;
    try {
      final prefs = await SharedPreferences.getInstance();
      saved = await prefs.setBool(widget.preference, true);
    } catch (_) {
      // This session may continue after explicit acknowledgement.
    }
    if (!mounted) return;
    if (!saved)
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text(
            'Could not save your choice. You may see this notice again.',
          ),
        ),
      );
    setState(() => acknowledged = true);
  }

  @override
  Widget build(BuildContext context) {
    if (acknowledged == null)
      return const Scaffold(body: Center(child: CircularProgressIndicator()));
    if (acknowledged!) return widget.child;
    return SafetyDisclaimer(onContinue: _continue, saving: saving);
  }
}

class SafetyDisclaimer extends StatelessWidget {
  const SafetyDisclaimer({super.key, this.onContinue, this.saving = false});
  final VoidCallback? onContinue;
  final bool saving;

  @override
  Widget build(BuildContext context) => _PrivacyPage(
    title: 'Safety Disclaimer',
    children: [
      const _Note(
        Icons.shield_outlined,
        'Before you use FraudLens',
        'FraudLens helps you review payments. It cannot verify a bank account, block a transfer, freeze a card or recover money.',
      ),
      const _Note(
        Icons.warning_amber_rounded,
        'An alert can be wrong',
        'A genuine payment can trigger an alert, and fraud can go unnoticed. Check your bank statement. If you see a payment you did not make, contact your bank through its official app or phone number right away.',
      ),
      const _Note(
        Icons.lock_outline,
        'Keep your credentials private',
        'Never share an OTP, PIN, password or full card number with Richie. AI answers can be inaccurate.',
      ),
      const _Note(
        Icons.tune_rounded,
        'You choose what to share',
        'Manual checks work without SMS or notification access. With permission, FraudLens can capture messages in the background and send payment details to its server. Location is optional. Android permissions stay on until you change them, even after sign-out.',
      ),
      TextButton.icon(
        onPressed: () => Navigator.of(context).push(
          MaterialPageRoute<void>(builder: (_) => const PrivacyPolicyScreen()),
        ),
        icon: const Icon(Icons.policy_outlined),
        label: const Text('Read Privacy Policy'),
      ),
      if (onContinue != null) ...[
        const SizedBox(height: 8),
        FilledButton(
          onPressed: saving ? null : onContinue,
          child: const Text(
            'I understand and want to continue',
            textAlign: TextAlign.center,
          ),
        ),
        TextButton(
          onPressed: saving
              ? null
              : () => context.read<AuthProvider>().logout(),
          child: const Text('Sign Out'),
        ),
      ],
    ],
  );
}

class PrivacyPolicyScreen extends StatelessWidget {
  const PrivacyPolicyScreen({super.key});

  @override
  Widget build(BuildContext context) => const _PrivacyPage(
    title: 'Privacy Policy',
    children: [
      _Note(
        Icons.person_outline,
        'Your account',
        'FraudLens stores your username, optional display name, email and optional profile photo on its server. The app keeps sign-in information and preferences on your device.',
      ),
      _Note(
        Icons.notifications_none_rounded,
        'Notifications and bank messages',
        'Android notification and SMS permissions can expose messages beyond payments. FraudLens looks for supported payment alerts. Pending events can include the original title and message text on your phone, even when the app is closed.',
      ),
      _Note(
        Icons.receipt_long_outlined,
        'Payment history and scoring',
        'Manual entries and extracted details such as amount, currency, merchant, time, payment source, bank and account ending go to the FraudLens server. It stores transactions, alerts and review decisions to show spending and assess unusual activity using payment history.',
      ),
      _Note(
        Icons.place_outlined,
        'Optional location',
        'With location access, a payment check can include device coordinates and a city name. These help assess whether a payment location is unusual.',
      ),
      _Note(
        Icons.chat_bubble_outline,
        'When you ask Richie',
        'If chat is configured, FraudLens sends your message, conversation history and account context to Google Gemini to generate a reply. Context can include your name, account labels, open alert count and up to five recent payments, including merchants, amounts and risk information.',
      ),
      _Note(
        Icons.settings_outlined,
        'Your choices',
        'Open Account & Settings, then Privacy and Payment Detection to manage access. Turning off access stops future capture from that source. It does not erase saved transactions. Permissions apply to this phone, so review them before switching accounts.',
      ),
      _Note(
        Icons.delete_outline,
        'Removing data',
        'To delete your account and associated payment records, open Manage account and choose Delete Account. Signing out leaves your account intact. Clearing app storage removes local preferences and pending events.',
      ),
    ],
  );
}

class _PrivacyPage extends StatelessWidget {
  const _PrivacyPage({required this.title, required this.children});
  final String title;
  final List<Widget> children;
  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(title)),
    body: SafeArea(
      top: false,
      child: Align(
        alignment: Alignment.topCenter,
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 560),
          child: ListView(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
            children: children,
          ),
        ),
      ),
    ),
  );
}

class _Note extends StatelessWidget {
  const _Note(this.icon, this.title, this.body);
  final IconData icon;
  final String title;
  final String body;
  @override
  Widget build(BuildContext context) {
    final colors = AppColors.of(context);
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: colors.surface,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: colors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(icon, color: colors.primarySoft, size: 21),
              const SizedBox(width: 10),
              Expanded(
                child: Text(
                  title,
                  style: const TextStyle(
                    fontWeight: FontWeight.w700,
                    fontSize: 16,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 9),
          Text(
            body,
            style: TextStyle(
              color: colors.textSecondary,
              height: 1.5,
              fontSize: 14,
            ),
          ),
        ],
      ),
    );
  }
}

class PaymentDetectionScreen extends StatefulWidget {
  const PaymentDetectionScreen({super.key});
  @override
  State<PaymentDetectionScreen> createState() => _PaymentDetectionScreenState();
}

class _PaymentDetectionScreenState extends State<PaymentDetectionScreen>
    with WidgetsBindingObserver {
  final service = NotificationListenerService.instance;
  List<bool>? permissions;
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _refresh();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _refresh();
  }

  Future<void> _refresh() async {
    final current = await Future.wait([
      service.isPermissionGranted(),
      service.isSmsPermissionGranted(),
      service.isLocationPermissionGranted(),
    ]);
    if (mounted) setState(() => permissions = current);
  }

  Future<void> _settings() async {
    try {
      await service.openAppSettings();
    } catch (_) {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'Open Android Settings, then Apps, FraudLens and Permissions.',
            ),
          ),
        );
    }
  }

  Widget _permission(
    int index,
    IconData icon,
    String title,
    String detail,
    Future<void> Function() request,
  ) {
    final enabled = permissions?[index];
    final colors = AppColors.of(context);
    return Card(
      color: colors.surface,
      margin: const EdgeInsets.only(bottom: 12),
      child: ListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 6),
        leading: Icon(icon, color: colors.primarySoft),
        title: Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
        subtitle: Text(detail),
        trailing: Text(
          enabled == null
              ? '…'
              : enabled
              ? 'On'
              : 'Off',
          style: TextStyle(
            color: enabled == true ? colors.primarySoft : colors.textMuted,
            fontWeight: FontWeight.w600,
          ),
        ),
        onTap: enabled == null
            ? null
            : () async {
                if (enabled && index != 0) {
                  await _settings();
                } else {
                  await request();
                }
                if (mounted) await _refresh();
              },
      ),
    );
  }

  @override
  Widget build(BuildContext context) => _PrivacyPage(
    title: 'Privacy',
    children: [
      const Padding(
        padding: EdgeInsets.only(bottom: 12),
        child: Text(
          'Payment Detection',
          style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700),
        ),
      ),
      const _Note(
        Icons.edit_outlined,
        'Manual checks',
        'Use Check Payment on Home to enter a payment yourself. No SMS or notification permission is required.',
      ),
      _permission(
        0,
        Icons.notifications_none_rounded,
        'UPI notifications',
        'Read supported payment alerts from apps like Google Pay and PhonePe.',
        service.requestPermission,
      ),
      _permission(
        1,
        Icons.sms_outlined,
        'Bank SMS',
        'Detect debit and credit messages as they arrive.',
        service.requestSmsPermission,
      ),
      _permission(
        2,
        Icons.place_outlined,
        'Optional location',
        'Include device location when checking a payment.',
        service.requestLocationPermission,
      ),
      const _Note(
        Icons.phone_android,
        'Device permissions',
        'Tap a method to manage access. For notifications, choose FraudLens in Android notification access. For SMS and location, use Permissions in Android app settings. These choices apply across accounts on this device.',
      ),
      OutlinedButton(
        onPressed: _settings,
        child: const Text('Open Android app settings'),
      ),
      const SizedBox(height: 12),
      ListTile(
        leading: const Icon(Icons.info_outline_rounded),
        title: const Text('Safety Disclaimer'),
        trailing: const Icon(Icons.chevron_right_rounded),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute<void>(builder: (_) => const SafetyDisclaimer()),
        ),
      ),
    ],
  );
}
