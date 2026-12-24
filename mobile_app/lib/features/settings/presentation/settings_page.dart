import 'package:flutter/material.dart';

import '../../../core/session/app_session.dart';
import '../../../core/storage/user_library.dart';
import '../../../core/theme/app_theme.dart';
import '../../auth/data/account_repository.dart';

class SettingsPage extends StatelessWidget {
  const SettingsPage({super.key, this.accountRepository});

  final AccountRepository? accountRepository;

  Future<void> _signOut() async {
    final token = await AccountTokenStore.read();
    if (token != null && accountRepository != null) {
      await accountRepository!.logout(token);
    }
    await AccountTokenStore.clear();
    UserLibrary.instance.clearInMemory();
    await AppSession.instance.signOut();
  }

  void _info(BuildContext context, String title, String body) {
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(title),
        content: SingleChildScrollView(child: Text(body)),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: const Text('Close')),
        ],
      ),
    );
  }

  Future<void> _clearHistory(BuildContext context) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Clear scan and recent history?'),
        content: const Text(
            'Saved hotels are kept. Scan history and recent comparisons on this device will be removed.'),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(ctx).pop(false),
              child: const Text('Cancel')),
          FilledButton(
              onPressed: () => Navigator.of(ctx).pop(true),
              child: const Text('Clear')),
        ],
      ),
    );
    if (ok == true) await UserLibrary.instance.clearHistory();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: ListenableBuilder(
        listenable: AppSession.instance,
        builder: (context, _) {
          final session = AppSession.instance;
          return ListView(
            padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
            children: [
              const _Section('Profile'),
              _Tile(
                leading: CircleAvatar(
                  backgroundColor: AppTheme.softBlue,
                  child: Text(
                    session.displayName.characters.first.toUpperCase(),
                    style: const TextStyle(
                        color: AppTheme.brandBlue, fontWeight: FontWeight.w700),
                  ),
                ),
                title: session.displayName.toUpperCase(),
                subtitle: session.isGuest
                    ? 'Guest account (independent)'
                    : session.email,
              ),
              const _Section('Preferences'),
              const _Tile(
                icon: Icons.payments_outlined,
                title: 'Currency',
                trailingText: 'RM',
              ),
              const _Tile(
                icon: Icons.language,
                title: 'Language',
                trailingText: 'English',
              ),
              const _Section('Privacy & Security'),
              _Tile(
                icon: Icons.share_outlined,
                title: 'Data Sharing',
                onTap: () => _info(
                  context,
                  'Data Sharing',
                  'Search text and hotel photos are sent to the herewego backend. '
                      'Photos are analysed with Google Cloud Vision and are not stored by this app. '
                      'Signed-in accounts store saved hotels, recent comparisons and scan history separately per account in the herewego backend database (passwords are salted and hashed on the server), and each guest device gets its own isolated guest account in the database. '
                      'No payment details or travel documents are collected.',
                ),
              ),
              _Tile(
                icon: Icons.info_outline,
                title: 'External Provider Notices',
                onTap: () => _info(
                  context,
                  'External Provider Notices',
                  'herewego compares information only. Booking, payment, refunds and cancellations '
                      'happen on the provider website you open. Prices show where they came from and '
                      'when they were retrieved, and may change before you book.',
                ),
              ),
              _Tile(
                icon: Icons.delete_outline,
                title: 'Clear scan & recent history',
                onTap: () => _clearHistory(context),
              ),
              const _Section('About'),
              const _Tile(
                icon: Icons.build_outlined,
                title: 'App Version',
                trailingText: 'v1.1.0',
              ),
              _Tile(
                icon: Icons.description_outlined,
                title: 'Terms of Service',
                onTap: () => _info(
                  context,
                  'Terms of Service',
                  'This is a capstone decision-support prototype, not a commercial booking service. '
                      'Information may be incomplete or out of date. Always confirm details with the provider.',
                ),
              ),
              const SizedBox(height: 20),
              FilledButton.icon(
                key: const Key('signOutButton'),
                onPressed: _signOut,
                icon: const Icon(Icons.logout),
                label: const Text('Sign Out'),
              ),
            ],
          );
        },
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const _Section(this.text);
  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 16, bottom: 8),
        child: Text(text,
            style: const TextStyle(
                fontWeight: FontWeight.w700, color: AppTheme.navy)),
      );
}

class _Tile extends StatelessWidget {
  const _Tile({
    this.icon,
    this.leading,
    required this.title,
    this.subtitle,
    this.trailingText,
    this.onTap,
  });

  final IconData? icon;
  final Widget? leading;
  final String title;
  final String? subtitle;
  final String? trailingText;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) => Card(
        margin: const EdgeInsets.only(bottom: 8),
        child: ListTile(
          onTap: onTap,
          leading: leading ?? Icon(icon, color: AppTheme.navy),
          title:
              Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
          subtitle: subtitle == null ? null : Text(subtitle!),
          trailing: trailingText != null
              ? Text(trailingText!)
              : (onTap != null ? const Icon(Icons.chevron_right) : null),
        ),
      );
}
