import 'package:flutter/material.dart';
import 'package:get/get.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../common.dart';
import '../../models/platform_model.dart';
import '../../models/state_model.dart';

class ForkUpdateCard extends StatelessWidget {
  const ForkUpdateCard({super.key});

  @override
  Widget build(BuildContext context) {
    final colors = Theme.of(context).colorScheme;
    final dark = colors.brightness == Brightness.dark;
    final accent = dark ? const Color(0xff86bdff) : const Color(0xff075fc8);
    final muted = colors.onSurface.withOpacity(.72);
    return Obx(() {
      final status = stateGlobal.forkUpdate;
      final available = status['available'] as String? ?? '';
      final upstream = status['upstream'] as String? ?? '';
      final url = status['url'] as String? ?? '';
      final newer = status['upstream_newer'] == true && upstream.isNotEmpty;
      final error = status['error'] == true;
      if (!newer && available.isEmpty && !error) {
        return const SizedBox.shrink();
      }
      final download = available.isNotEmpty && url.isNotEmpty;
      final headline = available.isNotEmpty
          ? translate('Fork update available')
          : translate(newer ? 'New upstream release' : 'Check for updates');
      final version = available.isNotEmpty
          ? available
          : newer
              ? upstream
              : '';
      final check = translate('Check for updates');
      return Container(
        margin: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 12),
        decoration: BoxDecoration(
          color: accent.withOpacity(dark ? .08 : .045),
          border: Border.all(color: accent.withOpacity(.23)),
          borderRadius: BorderRadius.circular(12),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(children: [
              Expanded(
                child: Text(headline,
                    style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        height: 1.35,
                        color: accent)),
              ),
              IconButton(
                tooltip: check,
                icon: const Icon(Icons.refresh_rounded, size: 18),
                color: muted,
                padding: EdgeInsets.zero,
                constraints:
                    const BoxConstraints.tightFor(width: 30, height: 32),
                onPressed: () => bind.mainGetSoftwareUpdateUrl(),
              ),
            ]),
            if (version.isNotEmpty)
              Align(
                alignment: AlignmentDirectional.centerStart,
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Text(version,
                      maxLines: 1,
                      style: TextStyle(
                          fontSize: 19,
                          fontWeight: FontWeight.w600,
                          height: 1.25,
                          color: colors.onSurface)),
                ),
              ),
            if (newer && available.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Wrap(spacing: 5, runSpacing: 2, children: [
                  Text(translate('New upstream release'),
                      style: TextStyle(color: muted, fontSize: 11)),
                  Text(upstream,
                      style: TextStyle(
                          color: muted,
                          fontSize: 11,
                          fontWeight: FontWeight.w600)),
                ]),
              ),
            if (available.isEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 5),
                child: Text(
                    translate(error
                        ? 'Release check unavailable. Please try again later.'
                        : 'No published fork update is available for this platform.'),
                    style: TextStyle(fontSize: 12, height: 1.45, color: muted)),
              ),
            if (download)
              Padding(
                padding: const EdgeInsets.only(top: 12),
                child: FilledButton.icon(
                  onPressed: () => launchUrl(Uri.parse(url),
                      mode: LaunchMode.externalApplication),
                  style: FilledButton.styleFrom(
                    minimumSize: const Size(0, 34),
                    tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    padding:
                        const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                    backgroundColor: const Color(0xff0766d5),
                    foregroundColor: Colors.white,
                    shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(7)),
                    textStyle: Theme.of(context)
                        .textTheme
                        .labelLarge
                        ?.copyWith(fontSize: 12, fontWeight: FontWeight.w500),
                  ),
                  icon: const Icon(Icons.download_rounded, size: 16),
                  label: Text(translate('Download fork release'),
                      textAlign: TextAlign.center),
                ),
              ),
          ],
        ),
      );
    });
  }
}
