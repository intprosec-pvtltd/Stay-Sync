import 'package:flutter/material.dart';

/// A greeting is an authenticated notification, not a PG announcement.
/// Display the exact message selected for the recipient, even years later.
class FestivalGreetingPage extends StatelessWidget {
  const FestivalGreetingPage({super.key,required this.title,required this.message,required this.createdAt});
  final String title;
  final String message;
  final String createdAt;

  @override
  Widget build(BuildContext context) {
    final theme=Theme.of(context);
    final colors=theme.colorScheme;
    final received=DateTime.tryParse(createdAt)?.toLocal();
    final date=received==null?null:MaterialLocalizations.of(context).formatFullDate(received);
    return Scaffold(
      appBar:AppBar(title:const Text('Festival wishes')),
      body:SafeArea(child:Center(child:SingleChildScrollView(
        padding:const EdgeInsets.all(20),
        child:ConstrainedBox(constraints:const BoxConstraints(maxWidth:480),child:Column(
          crossAxisAlignment:CrossAxisAlignment.stretch,children:[
            Card(
              clipBehavior:Clip.antiAlias,
              margin:EdgeInsets.zero,
              elevation:0,
              color:colors.surface,
              shape:RoundedRectangleBorder(borderRadius:BorderRadius.circular(24),
                side:BorderSide(color:colors.outlineVariant)),
              child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
                Container(
                  padding:const EdgeInsets.symmetric(horizontal:20,vertical:25),
                  decoration:const BoxDecoration(gradient:LinearGradient(
                    begin:Alignment.topLeft,end:Alignment.bottomRight,
                    colors:[Color(0xff42175d),Color(0xff792da5)],
                  )),
                  child:Column(children:[
                    ClipRRect(borderRadius:BorderRadius.circular(17),child:Image.asset(
                      'assets/branding/stay_sync_icon_square.png',width:94,height:94,
                      fit:BoxFit.contain,semanticLabel:'Stay Sync Manage',
                    )),
                    const SizedBox(height:14),
                    const Icon(Icons.celebration_outlined,color:Color(0xffffdf9b),size:42),
                    const SizedBox(height:10),
                    Text(title,textAlign:TextAlign.center,style:theme.textTheme.headlineSmall?.copyWith(
                      color:Colors.white,fontWeight:FontWeight.w800)),
                  ]),
                ),
                Padding(padding:const EdgeInsets.all(24),child:Column(children:[
                  if(date!=null)...[
                    Text(date,style:theme.textTheme.labelMedium?.copyWith(color:colors.onSurfaceVariant)),
                    const SizedBox(height:16),
                  ],
                  SelectableText(message,textAlign:TextAlign.center,style:theme.textTheme.bodyLarge?.copyWith(height:1.55)),
                  const SizedBox(height:22),
                  Text('Stay Sync Manage',style:theme.textTheme.labelLarge?.copyWith(
                    color:colors.primary,fontWeight:FontWeight.w700)),
                ])),
              ]),
            ),
            const SizedBox(height:18),
            FilledButton(onPressed:()=>Navigator.of(context).maybePop(),child:const Text('Close')),
          ],
        )),
      ))),
    );
  }
}
