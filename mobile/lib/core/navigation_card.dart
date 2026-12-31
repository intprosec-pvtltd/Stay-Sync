import 'package:flutter/material.dart';

/// A single accessible tap target, with a restrained press response.
class NavigationCard extends StatefulWidget {
  const NavigationCard({super.key, required this.title, required this.icon,
    required this.onTap, this.value, this.tint, this.minimumHeight=106});
  final String title;
  final IconData icon;
  final VoidCallback onTap;
  final String? value;
  final Color? tint;
  final double minimumHeight;
  @override State<NavigationCard> createState()=>_NavigationCardState();
}
class _NavigationCardState extends State<NavigationCard> {
  bool pressed=false;
  @override Widget build(BuildContext context) {
    final theme=Theme.of(context);
    final color=widget.tint??theme.colorScheme.primary;
    final reduce=MediaQuery.of(context).disableAnimations;
    return AnimatedScale(scale:pressed && !reduce ? .975 : 1.0,
      duration:reduce?Duration.zero:const Duration(milliseconds:120),
      curve:Curves.easeOutCubic,
      child:Card(margin:EdgeInsets.zero,elevation:0,clipBehavior:Clip.antiAlias,
        color:Color.alphaBlend(color.withValues(alpha:.045),theme.colorScheme.surface),
        shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(20),
          side:BorderSide(color:theme.colorScheme.outlineVariant)),
        child:InkWell(onTap:widget.onTap,onHighlightChanged:(v){if(mounted)setState(()=>pressed=v);},
          child:ConstrainedBox(constraints:BoxConstraints(minHeight:widget.minimumHeight),
            child:Padding(padding:const EdgeInsets.all(14),
              child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
                // Use the same header height for ordinary and numeric cards.
                // Wrap long currency values instead of clipping or scaling text down.
                ConstrainedBox(constraints:const BoxConstraints(minHeight:32),
                  child:Row(crossAxisAlignment:CrossAxisAlignment.start,children:[
                    Padding(padding:const EdgeInsets.only(top:3),
                      child:Icon(widget.icon,color:color,size:26)),
                    if(widget.value!=null)...[
                      const SizedBox(width:8),
                      Expanded(child:Text(widget.value!,textAlign:TextAlign.end,
                        style:theme.textTheme.headlineSmall?.copyWith(fontWeight:FontWeight.w800))),
                    ],
                  ])),
                const SizedBox(height:10),
                Text(widget.title,style:theme.textTheme.titleSmall?.copyWith(fontWeight:FontWeight.w700)),
              ]))))));
  }
}

/// Rows grow to the height of their tallest label instead of clipping text.
List<Widget> navigationRows(List<Widget> cards,int columns,{double gap=10})=>[
  for(var start=0;start<cards.length;start+=columns)...[
    if(start>0)SizedBox(height:gap),
    if(columns==1)cards[start] else IntrinsicHeight(child:Row(
      crossAxisAlignment:CrossAxisAlignment.stretch,children:[
        for(var i=0;i<columns;i++)...[
          if(i>0)SizedBox(width:gap),
          Expanded(child:start+i<cards.length?cards[start+i]:const SizedBox.shrink()),
        ],
      ])),
  ],
];
