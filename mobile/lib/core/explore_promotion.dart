import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'design.dart';

/// This channel can open only the public Stay Sync Explore home page.
Future<void> openStaySyncExplore(BuildContext context) async {
  try {
    await const MethodChannel('staysync/explore').invokeMethod<void>('open');
  } catch (_) {
    if(context.mounted) feedback(context,'Open staysyncexplore.com in your browser.');
  }
}

Future<void> showExplorePromotion(BuildContext context) async {
  await showDialog<void>(
    context:context,
    barrierDismissible:true,
    builder:(_)=>const ExplorePromotionDialog(),
  );
}

class ExplorePromotionDialog extends StatelessWidget {
  const ExplorePromotionDialog({super.key});
  @override
  Widget build(BuildContext context) {
    final theme=Theme.of(context);
    final colors=theme.colorScheme;
    return Dialog(
      insetPadding:const EdgeInsets.symmetric(horizontal:20,vertical:24),
      clipBehavior:Clip.antiAlias,
      backgroundColor:colors.surface,
      shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(25)),
      child:ConstrainedBox(
        constraints:const BoxConstraints(maxWidth:390),
        child:SingleChildScrollView(
          child:Column(mainAxisSize:MainAxisSize.min,crossAxisAlignment:CrossAxisAlignment.stretch,children:[
            Stack(children:[
              AspectRatio(aspectRatio:1.55,child:Image.asset(
                'assets/branding/explore_promotion_6049.webp',
                fit:BoxFit.cover,excludeFromSemantics:true,
              )),
              Positioned(top:10,right:10,child:Material(
                color:colors.surface,shape:const CircleBorder(),elevation:2,
                child:IconButton(tooltip:'Close Explore promotion',
                  onPressed:()=>Navigator.of(context).pop(),
                  icon:Icon(Icons.close,color:colors.onSurface)),
              )),
            ]),
            Padding(padding:const EdgeInsets.fromLTRB(22,21,22,22),child:Column(
              crossAxisAlignment:CrossAxisAlignment.start,children:[
                Text('Stay Sync Explore',style:theme.textTheme.titleMedium?.copyWith(
                  color:colors.primary,fontWeight:FontWeight.w800)),
                const SizedBox(height:9),
                Text('Find your next stay',style:theme.textTheme.headlineSmall?.copyWith(
                  fontWeight:FontWeight.w900,letterSpacing:-.5)),
                const SizedBox(height:8),
                Text('Discover PGs and available accommodation. Find a place that feels like home.',
                  style:theme.textTheme.bodyMedium?.copyWith(color:colors.onSurfaceVariant)),
                const SizedBox(height:16),
                Wrap(spacing:16,runSpacing:10,children:[
                  _ExploreFeature(icon:Icons.location_on_outlined,label:'Explore locations'),
                  _ExploreFeature(icon:Icons.bed_outlined,label:'Discover PGs'),
                ]),
                const SizedBox(height:20),
                SizedBox(width:double.infinity,child:FilledButton(
                  onPressed:()async {
                    await openStaySyncExplore(context);
                    if(context.mounted)Navigator.of(context).pop();
                  },
                  child:const Text('Explore PGs'),
                )),
              ],
            )),
          ]),
        ),
      ),
    );
  }
}

class _ExploreFeature extends StatelessWidget {
  const _ExploreFeature({required this.icon,required this.label});
  final IconData icon;
  final String label;
  @override
  Widget build(BuildContext context) {
    final theme=Theme.of(context);
    return Row(mainAxisSize:MainAxisSize.min,children:[
      Icon(icon,size:19,color:theme.colorScheme.primary),
      const SizedBox(width:6),
      Flexible(child:Text(label,style:theme.textTheme.labelMedium)),
    ]);
  }
}
