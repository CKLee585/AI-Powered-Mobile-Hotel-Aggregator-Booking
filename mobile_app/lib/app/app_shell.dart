import 'package:flutter/material.dart';

import '../core/theme/app_theme.dart';
import '../features/library/presentation/saved_history_page.dart';
import '../features/search/domain/hotel_repository.dart';
import '../features/search/presentation/discovery_page.dart';
import '../features/settings/presentation/settings_page.dart';

/// Bottom-navigation shell: Home, Saved, History, Settings.
///
/// Home is the unchanged [DiscoveryPage]. The other tabs are built the first
/// time they are opened and then kept alive.
class AppShell extends StatefulWidget {
  const AppShell({super.key, required this.repository});

  final HotelRepository repository;

  @override
  State<AppShell> createState() => _AppShellState();
}

class _AppShellState extends State<AppShell> {
  int _index = 0;
  final _opened = <int>{0};

  Widget _page(int i) => switch (i) {
        0 => DiscoveryPage(repository: widget.repository),
        1 => const SavedHistoryPage(initialTab: 0),
        2 => const SavedHistoryPage(initialTab: 1),
        _ => const SettingsPage(),
      };

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: IndexedStack(
        index: _index,
        children: [
          for (var i = 0; i < 4; i++)
            _opened.contains(i) ? _page(i) : const SizedBox.shrink(),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        backgroundColor: Colors.white,
        indicatorColor: AppTheme.brandBlue,
        onDestinationSelected: (i) => setState(() {
          _index = i;
          _opened.add(i);
        }),
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.home_outlined),
            selectedIcon: Icon(Icons.home, color: Colors.white),
            label: 'Home',
          ),
          NavigationDestination(
            icon: Icon(Icons.bookmark_border),
            selectedIcon: Icon(Icons.bookmark, color: Colors.white),
            label: 'Saved',
          ),
          NavigationDestination(
            icon: Icon(Icons.history),
            selectedIcon: Icon(Icons.history, color: Colors.white),
            label: 'History',
          ),
          NavigationDestination(
            icon: Icon(Icons.settings_outlined),
            selectedIcon: Icon(Icons.settings, color: Colors.white),
            label: 'Settings',
          ),
        ],
      ),
    );
  }
}
