import 'dart:typed_data';
import 'dart:ui' as ui;
import 'package:flutter/material.dart';
import 'managed_dialog.dart';

/// A square export matching the circular crop preview, without distortion.
Future<Uint8List?> cropProfilePhoto(BuildContext context, Uint8List bytes) async {
  final codec = await ui.instantiateImageCodec(bytes);
  final ui.FrameInfo frame;
  try { frame = await codec.getNextFrame(); } finally { codec.dispose(); }
  try {
    if (!context.mounted) return null;
    return await showManagedDialog<Uint8List>(
      context: context,
      builder: (_) => _PhotoCropDialog(image: frame.image),
    );
  } finally { frame.image.dispose(); }
}

class _PhotoCropDialog extends StatefulWidget {
  const _PhotoCropDialog({required this.image});
  final ui.Image image;
  @override State<_PhotoCropDialog> createState() => _PhotoCropDialogState();
}
class _PhotoCropDialogState extends State<_PhotoCropDialog> {
  double zoom = 1;
  Offset center = Offset.zero;
  bool saving = false;
  String? error;
  Rect cropRect() {
    final w = widget.image.width.toDouble(), h = widget.image.height.toDouble();
    final side = (w < h ? w : h) / zoom;
    final x = (w / 2 + center.dx - side / 2).clamp(0.0, w - side).toDouble();
    final y = (h / 2 + center.dy - side / 2).clamp(0.0, h - side).toDouble();
    return Rect.fromLTWH(x, y, side, side);
  }
  Future<void> save() async {
    setState(() { saving = true; error = null; });
    final recorder = ui.PictureRecorder();
    Canvas(recorder).drawImageRect(widget.image, cropRect(), const Rect.fromLTWH(0,0,768,768), Paint()..filterQuality=FilterQuality.high);
    final picture=recorder.endRecording();
    try {
      final result=await picture.toImage(768,768);
      try {
        final bytes=await result.toByteData(format:ui.ImageByteFormat.png);
        if(bytes==null) throw StateError('Unable to encode the photo');
        if(mounted&&ModalRoute.of(context)?.isCurrent==true) Navigator.pop(context,bytes.buffer.asUint8List());
      } finally { result.dispose(); }
    } catch (_) {
      if(mounted)setState(()=>error='Unable to prepare the photo. Please try again.');
    } finally { picture.dispose(); if(mounted)setState(()=>saving=false); }
  }
  @override Widget build(BuildContext context) => AlertDialog(
    title: const Text('Adjust profile photo'),
    scrollable:true,
    content: Column(mainAxisSize: MainAxisSize.min, children: [
      const Text('Drag to position your face. Zoom to adjust the crop.'),
      const SizedBox(height:16),
      LayoutBuilder(builder:(context,box){
        final side=box.maxWidth.clamp(1.0,280.0).toDouble();
        return GestureDetector(onPanUpdate:saving?null:(event){
          final crop=cropRect();
          setState((){
            final w=widget.image.width.toDouble(),h=widget.image.height.toDouble();
            center=Offset((crop.center.dx-w/2-event.delta.dx*crop.width/side).clamp(-(w-crop.width)/2,(w-crop.width)/2).toDouble(),
               (crop.center.dy-h/2-event.delta.dy*crop.height/side).clamp(-(h-crop.height)/2,(h-crop.height)/2).toDouble());
          });
        },child:ClipOval(child:CustomPaint(size:Size.square(side),painter:_CropPainter(widget.image,cropRect()))));
      }),
      Slider(value:zoom,min:1,max:4,onChanged:saving?null:(v)=>setState(()=>zoom=v)),
      TextButton(onPressed:saving?null:()=>setState((){zoom=1;center=Offset.zero;}),child:const Text('Reset')),
      if(error!=null)Text(error!,style:TextStyle(color:Theme.of(context).colorScheme.error)),
    ]),
    actions:[TextButton(onPressed:saving?null:()=>Navigator.pop(context),child:const Text('Cancel')),
      FilledButton(onPressed:saving?null:save,child:Text(saving?'Saving…':'Save photo'))],
  );
}
class _CropPainter extends CustomPainter {
  _CropPainter(this.image,this.source);
  final ui.Image image;
  final Rect source;
  @override void paint(Canvas canvas,Size size)=>canvas.drawImageRect(image,source,Offset.zero & size,Paint()..filterQuality=FilterQuality.high);
  @override bool shouldRepaint(covariant _CropPainter oldDelegate)=>oldDelegate.source!=source||oldDelegate.image!=image;
}
