import 'dart:async';

import 'package:flutter/material.dart';
import '../../../core/navigation/safe_external_redirection.dart';
import '../../../core/theme/app_theme.dart';

import '../../search/domain/stay_filters.dart';
import '../data/provider_repository.dart';
import '../domain/provider_website_links.dart';
import '../domain/provider_price_ranking.dart';

class ProviderComparison extends StatefulWidget {
  const ProviderComparison(
      {super.key,
      this.hotelId,
      this.query,
      this.hotelName,
      this.address = '',
      required this.initialFilters,
      this.repository})
      : assert((hotelId == null) != (query == null));
  final String? hotelId;
  final String? query;
  final String? hotelName;
  final String address;
  final Set<String> initialFilters;
  final ProviderRepository? repository;

  @override
  State<ProviderComparison> createState() => _ProviderComparisonState();
}

class _ProviderComparisonState extends State<ProviderComparison> {
  late final _repository = widget.repository ?? ProviderRepository();
  late final _filters = Set.of(widget.initialFilters);
  final _budget = TextEditingController(text: '500');
  final _today = DateUtils.dateOnly(DateTime.now());
  late var _dates = DateTimeRange(
      start: _today.add(const Duration(days: 1)),
      end: _today.add(const Duration(days: 2)));
  var _adults = 2;
  var _rooms = 1;
  var _loading = false;
  var _checked = false;
  List<ProviderRate> _rates = [];
  String? _error;
  String? _matchedName;
  String? _openingProvider;
  Timer? _expiryTimer;

  @override
  void initState() {
    super.initState();
    _compare();
  }

  @override
  void dispose() {
    _expiryTimer?.cancel();
    _budget.dispose();
    if (widget.repository == null) _repository.close();
    super.dispose();
  }

  void _change(VoidCallback apply) => setState(() {
        _expiryTimer?.cancel();
        apply();
        _rates = [];
        _error = null;
        _checked = false;
      });

  Future<void> _pickDates() async {
    final dates = await showDateRangePicker(
        context: context,
        initialDateRange: _dates,
        firstDate: _today,
        lastDate: _today.add(const Duration(days: 500)));
    if (!mounted || dates == null) return;
    if (dates.duration.inDays < 1 || dates.duration.inDays > 90) {
      setState(() => _error = 'Choose a stay between 1 and 90 nights.');
      return;
    }
    _change(() => _dates = dates);
  }

  Future<void> _compare({bool forceRefresh = false}) async {
    if (_loading) return;
    _expiryTimer?.cancel();
    final budget = _filters.contains('Budget-friendly')
        ? int.tryParse(_budget.text)
        : null;
    if (_filters.contains('Budget-friendly') &&
        (budget == null || budget < 1 || budget > 100000)) {
      setState(() => _error = 'Enter a nightly limit from RM1 to RM100,000.');
      return;
    }
    setState(() {
      _loading = true;
      _checked = true;
      _error = null;
      _rates = [];
    });
    try {
      final result = await _repository.search(
          hotelId: widget.hotelId,
          query: widget.query,
          checkin: _dates.start,
          checkout: _dates.end,
          adults: _adults,
          rooms: _rooms,
          filters: _filters,
          budget: budget,
          forceRefresh: forceRefresh);
      if (mounted) {
        setState(() {
          _rates = result.rates;
          _matchedName = result.hotelName;
        });
        _scheduleExpiry();
      }
    } on StateError catch (error) {
      if (mounted) setState(() => _error = error.message);
    } catch (_) {
      if (mounted) {
        setState(
            () => _error = 'Cannot reach the offer service. Please try again.');
      }
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _scheduleExpiry() {
    _expiryTimer?.cancel();
    final now = DateTime.now();
    final times = _rates
        .map((rate) => rate.expires)
        .whereType<DateTime>()
        .where((time) => time.isAfter(now))
        .toList()
      ..sort();
    if (times.isEmpty) return;
    _expiryTimer = Timer(
        times.first.difference(now) + const Duration(milliseconds: 1), () {
      if (!mounted) return;
      setState(() {});
      _scheduleExpiry();
    });
  }

  Future<void> _openProvider(String provider, String hotelName, Uri url,
      {required bool isPropertyLink, ProviderRate? rate}) async {
    if (_openingProvider != null) return;
    final quoteSummary = rate == null ? null : _quoteSummary(rate);
    setState(() => _openingProvider = provider);
    var destination = url;
    var matched = isPropertyLink;
    try {
      if (!matched) {
        final resolved = await _repository.resolvePropertyLink(
            provider: provider,
            hotelName: hotelName,
            hotelId: widget.hotelId,
            checkin: _dates.start,
            checkout: _dates.end,
            adults: _adults,
            rooms: _rooms);
        if (resolved != null) {
          destination = resolved;
          matched = true;
        }
      }
    } catch (_) {
      // Retain a hotel-name search fallback; never silently open a blank home page.
    } finally {
      if (mounted) setState(() => _openingProvider = null);
    }
    if (!mounted) return;
    await showSafeRedirectionDialog(
        context, provider, hotelName, destination.toString(),
        propertyLinkAvailable: matched,
        quoteSummary: quoteSummary,
        quoteExpiresAt: rate?.expires);
  }

  String _quoteSummary(ProviderRate rate) {
    final dates = MaterialLocalizations.of(context);
    return [
      '${dates.formatShortDate(_dates.start)} to ${dates.formatShortDate(_dates.end)}',
      '$_adults adults, $_rooms ${_rooms == 1 ? 'room' : 'rooms'}, '
          '${_dates.duration.inDays} ${_dates.duration.inDays == 1 ? 'night' : 'nights'}',
      _amountLabel(rate),
      if (rate.stayAmount != null)
        'Quoted stay amount: ${rate.currency} ${rate.stayAmount!.toStringAsFixed(2)}',
      rate.roomName ?? 'Room type not supplied by source',
      switch (rate.taxInclusion) {
        'included' => 'Taxes and fees included',
        'excluded' => 'Taxes and fees extra',
        _ => 'Tax inclusion not confirmed',
      },
      ...rate.conditions,
      if (rate.bookingLinkKind != 'quote') rate.bookingLinkNotice,
      if (rate.hasDiscount)
        'Discount eligibility must be confirmed on the provider.',
    ].join('\n');
  }

  @override
  Widget build(BuildContext context) {
    final dates = MaterialLocalizations.of(context);
    final hotelName = _matchedName ?? widget.hotelName ?? widget.query ?? '';
    final ranking = ProviderPriceRanking(_rates,
        rooms: _rooms, nights: _dates.duration.inDays);
    final websites = buildProviderWebsiteLinks(
        hotelName: hotelName,
        address: widget.address,
        checkin: _dates.start,
        checkout: _dates.end,
        adults: _adults,
        rooms: _rooms);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Row(children: [
        Expanded(
            child: Text(
                _matchedName ?? widget.query ?? 'Compare provider offers',
                style: Theme.of(context).textTheme.titleLarge)),
        IconButton(
          tooltip: 'Refresh hotel prices',
          onPressed: _loading ? null : () => _compare(forceRefresh: true),
          icon: const Icon(Icons.refresh),
        ),
      ]),
      Text('${dates.formatCompactDate(_dates.start)} to '
          '${dates.formatCompactDate(_dates.end)} | $_adults '
          '${_adults == 1 ? 'adult' : 'adults'} | $_rooms '
          '${_rooms == 1 ? 'room' : 'rooms'}'),
      const SizedBox(height: 12),
      _priceSummary(ranking),
      for (final notice in _rates
          .map((rate) => rate.identityNotice)
          .whereType<String>()
          .toSet())
        Padding(padding: const EdgeInsets.only(top: 8), child: Text(notice)),
      if (_error != null) Text(_error!),
      for (final rate in ranking.ordered)
        _rateCard(rate, ranking, dates,
            fallback: websites
                .where((website) => website.provider == rate.provider)
                .firstOrNull),
      for (final website in websites.where((website) =>
          !ranking.comparable.any((rate) => rate.provider == website.provider)))
        _websiteTile(website, hotelName),
      const Divider(height: 24),
      ListTile(
          contentPadding: EdgeInsets.zero,
          leading: const Icon(Icons.date_range),
          title: Text(
              '${dates.formatCompactDate(_dates.start)} to ${dates.formatCompactDate(_dates.end)}'),
          onTap: _loading ? null : _pickDates),
      DropdownButton<int>(
          value: _adults,
          items: [
            for (final n in [1, 2, 3, 4])
              DropdownMenuItem(
                  value: n, child: Text('$n ${n == 1 ? "adult" : "adults"}'))
          ],
          onChanged: _loading
              ? null
              : (n) {
                  if (n != null) {
                    _change(() {
                      _adults = n;
                      if (_rooms > n) _rooms = n;
                    });
                  }
                }),
      DropdownButton<int>(
          value: _rooms,
          items: [
            for (var n = 1; n <= _adults; n++)
              DropdownMenuItem(
                  value: n, child: Text('$n ${n == 1 ? "room" : "rooms"}'))
          ],
          onChanged: _loading
              ? null
              : (n) {
                  if (n != null) _change(() => _rooms = n);
                }),
      Wrap(spacing: 6, children: [
        for (final label in stayFilterKeys.keys)
          FilterChip(
              label: Text(label),
              selected: _filters.contains(label),
              onSelected: _loading
                  ? null
                  : (on) => _change(() {
                        if (on) {
                          _filters.add(label);
                        } else {
                          _filters.remove(label);
                        }
                      }))
      ]),
      if (_filters.contains('Budget-friendly'))
        TextField(
            controller: _budget,
            enabled: !_loading,
            keyboardType: TextInputType.number,
            decoration: const InputDecoration(
                labelText: 'Maximum shown rate per night (MYR)'),
            onChanged: (_) => _change(() {})),
      const SizedBox(height: 12),
      FilledButton.icon(
          onPressed: _loading ? null : _compare,
          icon: const Icon(Icons.compare_arrows),
          label: Text(_loading ? 'Checking offers…' : 'Check offers')),
    ]);
  }

  Widget _priceSummary(ProviderPriceRanking ranking) {
    final expired = _rates.any((rate) =>
        rate.expires != null && !rate.expires!.isAfter(DateTime.now()));
    final statuses = _rates.map((rate) => rate.status).toSet();
    final unavailableTitle =
        switch (statuses.length == 1 ? statuses.first : '') {
      'unmapped' => 'Hotel price listing not matched',
      'no_match' => 'No matching live rate',
      'error' => 'Price lookup could not complete',
      'not_configured' => 'Price source is not configured',
      'unverified' => 'Price could not be verified',
      _ => 'Live prices unavailable',
    };
    final title = _loading
        ? 'Checking prices...'
        : !_checked
            ? 'Stay changed - check offers again'
            : ranking.comparable.isEmpty
                ? (expired ? 'Prices need refreshing' : unavailableTitle)
                : ranking.comparable.length == 1
                    ? 'Available rate'
                    : 'Lowest shown rate';
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text(title,
          key: const ValueKey('price-summary'),
          style: Theme.of(context).textTheme.titleMedium),
      if (_loading) const LinearProgressIndicator(),
      if (!_loading && _checked && ranking.comparable.isNotEmpty) ...[
        Text(
            '${ranking.comparable.first.provider} - '
            '${_amountLabel(ranking.comparable.first)}',
            style: Theme.of(context).textTheme.titleLarge),
        Text('${ranking.comparable.length} returned '
            '${ranking.comparable.length == 1 ? 'rate' : 'rates'} for $_adults '
            '${_adults == 1 ? 'adult' : 'adults'}, $_rooms '
            '${_rooms == 1 ? 'room' : 'rooms'}, ${_dates.duration.inDays} '
            '${_dates.duration.inDays == 1 ? 'night' : 'nights'}.'),
        Container(
          key: const ValueKey('price-update-notice'),
          margin: const EdgeInsets.only(top: 8),
          padding: const EdgeInsets.all(12),
          decoration: BoxDecoration(
            color: AppTheme.softBlue,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: const Color(0xFFD6DAEE)),
          ),
          child: const Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.info_outline, size: 18, color: AppTheme.brandBlue),
              SizedBox(width: 8),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Prices may update on the provider website',
                      style: TextStyle(
                        fontWeight: FontWeight.w700,
                        color: AppTheme.navy,
                      ),
                    ),
                    SizedBox(height: 2),
                    Text(
                      'Shown rates are snapshots compared by nightly amount. '
                      'Live prices can update on Booking.com, Agoda, or Trip.com '
                      'based on real-time room availability; taxes, room types '
                      'and cancellation terms can differ. Confirm the final '
                      'total before booking.',
                      style: TextStyle(fontSize: 12),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        if (ranking.comparable.any((rate) => rate.unverifiedFilters.isNotEmpty))
          const Padding(
            padding: EdgeInsets.only(top: 8),
            child: Text(
                'Some stay preferences are not confirmed. Available prices '
                'are shown below with a notice for each affected offer.',
                style: TextStyle(fontWeight: FontWeight.w600)),
          ),
      ],
      if (!_loading && _checked && ranking.comparable.isEmpty) ...[
        if (expired)
          const Text(
              'These quotes have expired. Refresh to check current availability.'),
        if (_rates.isEmpty && _error == null)
          const Text('No current price was returned for this stay.'),
        for (final reason in (expired ? <ProviderRate>[] : _rates)
            .map((rate) => rate.detail)
            .where((text) => text.isNotEmpty)
            .toSet())
          Padding(padding: const EdgeInsets.only(top: 4), child: Text(reason)),
        TextButton.icon(
            onPressed: _pickDates,
            icon: const Icon(Icons.date_range),
            label: const Text('Change dates')),
      ],
    ]);
  }

  String _amountLabel(ProviderRate rate) {
    final amount =
        rate.nightlyAmount(rooms: _rooms, nights: _dates.duration.inDays);
    if (amount == null || rate.currency.isEmpty) {
      return 'Price basis unavailable';
    }
    final currency = rate.currency == 'MYR' ? 'RM' : rate.currency;
    return '$currency ${amount.toStringAsFixed(2)} / night'
        '${_rooms > 1 ? ' ($_rooms rooms)' : ''}';
  }

  Widget _rateCard(ProviderRate rate, ProviderPriceRanking ranking,
      MaterialLocalizations dates,
      {ProviderWebsiteLink? fallback}) {
    final canOpen = rate.url != null || fallback != null;
    void open() => _openProvider(
        rate.provider,
        _matchedName ?? widget.hotelName ?? widget.query ?? 'Selected hotel',
        rate.url ?? fallback!.url,
        isPropertyLink: rate.url != null && rate.isPropertyLink,
        rate: rate.url == null ? null : rate);
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Card(
          key: ValueKey('rate-${rate.provider}'),
          shape: ranking.isLowest(rate)
              ? RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(16),
                  side: const BorderSide(color: Color(0xFF167D54), width: 1.5))
              : null,
          child: ListTile(
            isThreeLine: true,
            title: Text(rate.provider,
                style: const TextStyle(
                    fontWeight: FontWeight.w800, color: AppTheme.navy)),
            subtitle:
                Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              if (ranking.isLowest(rate))
                const Text('Lowest shown rate',
                    style: TextStyle(
                        fontWeight: FontWeight.w700, color: AppTheme.green)),
              Text(_amountLabel(rate),
                  style: Theme.of(context)
                      .textTheme
                      .titleLarge
                      ?.copyWith(fontSize: 18)),
              Text(rate.sourceLabel),
              if (rate.unverifiedFilters.isNotEmpty)
                Text(
                    'Preferences not confirmed: ${rate.unverifiedFilters.join(', ')}.',
                    style: const TextStyle(fontWeight: FontWeight.w600)),
              if (rate.source == 'cached')
                const Text('Cached price - original retrieval time below'),
              Text(rate.roomName ?? 'Room type not supplied by source'),
              if (rate.hasDiscount)
                const Text('Promotional rate - check conditions',
                    style: TextStyle(fontWeight: FontWeight.w600)),
              for (final condition in rate.conditions) Text(condition),
              Text(rate.url == null
                  ? 'Quote link unavailable; opens a hotel search instead.'
                  : rate.bookingLinkNotice),
              Text(switch (rate.taxInclusion) {
                'included' => 'Taxes and fees included',
                'excluded' => 'Taxes and fees extra',
                _ => 'Tax inclusion not confirmed',
              }),
              Text(rate.detail),
              if (rate.breakdown != null) ...[
                Text('Base for full stay: ${rate.currency} '
                    '${rate.breakdown!.base.toStringAsFixed(2)}'),
                Text('Taxes/fees: '
                    '${rate.currency} ${rate.breakdown!.fees.toStringAsFixed(2)}'),
                Text(
                    'Total for full stay: ${rate.currency} '
                    '${rate.breakdown!.total.toStringAsFixed(2)}',
                    style: const TextStyle(fontWeight: FontWeight.w600)),
              ] else ...[
                if (rate.stayAmount != null)
                  Text('Quoted stay amount: ${rate.currency} '
                      '${rate.stayAmount!.toStringAsFixed(2)}'),
                if (rate.note != null) Text(rate.note!),
              ],
              if (rate.retrieved != null) _rateTimestamp(rate, dates),
              if (canOpen)
                Padding(
                  padding: const EdgeInsets.only(top: 10),
                  child: SizedBox(
                    width: double.infinity,
                    child: ranking.isLowest(rate)
                        ? FilledButton.icon(
                            onPressed: _openingProvider != null ? null : open,
                            icon: const Icon(Icons.open_in_new, size: 18),
                            label: const Text('Go to Provider'))
                        : OutlinedButton.icon(
                            style: OutlinedButton.styleFrom(
                                minimumSize: const Size(0, 48),
                                shape: const StadiumBorder()),
                            onPressed: _openingProvider != null ? null : open,
                            icon: const Icon(Icons.open_in_new, size: 18),
                            label: const Text('Go to Provider')),
                  ),
                ),
            ]),
            trailing: _openingProvider == rate.provider
                ? const SizedBox.square(
                    dimension: 24,
                    child: CircularProgressIndicator(strokeWidth: 2))
                : null,
            onTap: canOpen ? open : null,
          )),
    );
  }

  Widget _rateTimestamp(ProviderRate rate, MaterialLocalizations dates) {
    final timestamp = rate.retrieved!.toLocal();
    return Text('Retrieved ${dates.formatShortDate(timestamp)} '
        '${dates.formatTimeOfDay(TimeOfDay.fromDateTime(timestamp))}');
  }

  Widget _websiteTile(ProviderWebsiteLink website, String hotelName) {
    final current = _rates
        .where((rate) => rate.provider == website.provider && rate.url != null);
    final rate = current.isEmpty ? null : current.first;
    final url = rate?.url ?? website.url;
    return ListTile(
      key: ValueKey('website-${website.provider}'),
      contentPadding: EdgeInsets.zero,
      title: Text(website.provider),
      subtitle: Text([
        rate?.linkLabel ?? website.label,
        if (rate != null && rate.price == null) rate.detail,
      ].join('\n')),
      trailing: _openingProvider == website.provider
          ? const SizedBox(
              width: 24,
              height: 24,
              child: CircularProgressIndicator(strokeWidth: 2))
          : const Icon(Icons.open_in_new),
      onTap: () => _openProvider(website.provider,
          hotelName.isEmpty ? 'Hotel comparison' : hotelName, url,
          isPropertyLink: rate?.isPropertyLink ?? false,
          rate: rate?.nightlyAmount(
                      rooms: _rooms, nights: _dates.duration.inDays) ==
                  null
              ? null
              : rate),
    );
  }
}
