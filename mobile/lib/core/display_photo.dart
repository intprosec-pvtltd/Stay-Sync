import 'dart:async';
import 'dart:typed_data';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import '../app/controller.dart';
import 'photo_crop.dart';
import 'screen_privacy.dart';
import 'api_client.dart';
import 'managed_dialog.dart';

/// Authenticated private profile/property photo. No public media URLs.
class DisplayPhotoWidget extends StatefulWidget {
  const DisplayPhotoWidget({super.key, required this.kind, required this.id,
    required this.revision, this.editable = false, this.size = 76, this.viewable = false, this.protectPreview = false});
  final String kind;
  final int id;
  final int revision;
  final bool editable, viewable, protectPreview;
  final double size;

  @override
  State<DisplayPhotoWidget> createState() => _DisplayPhotoWidgetState();
}

class _DisplayPhotoWidgetState extends State<DisplayPhotoWidget> {
  Uint8List? bytes;
  bool busy = false;
  bool loaded = false;
  bool loadFailed = false;
  int loadGeneration = 0;
  int? savedRevision;
  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!loaded) { loaded = true; _load(); }
  }
  @override
  void didUpdateWidget(covariant DisplayPhotoWidget oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.revision != widget.revision || oldWidget.id != widget.id ||
        oldWidget.kind != widget.kind) {
      if(oldWidget.id!=widget.id||oldWidget.kind!=widget.kind){
        bytes=null; savedRevision=null; loadFailed=false;
      }
      // The initiating editor already has the successful upload or removal.
      if(savedRevision==widget.revision && oldWidget.id==widget.id && oldWidget.kind==widget.kind){
        ++loadGeneration; savedRevision=null;
      } else { savedRevision=null; _load(); }
    }
  }
  String get path => '/identity/display-photos/${widget.kind}/${widget.id}';

  Future<void> _load() async {
    final generation = ++loadGeneration;
    if (widget.revision == 0) {
      if (mounted) setState(() {bytes = null;loadFailed=false;});
      return;
    }
    if(mounted)setState(()=>loadFailed=false);
    try {
      final result = await AppScope.read(context).api.download(path);
      if (mounted && generation == loadGeneration) setState(() {bytes = result;loadFailed=false;});
    } catch (_) {
      if (mounted && generation == loadGeneration) setState((){bytes=null;loadFailed=true;});
    }
  }

  Future<void> _choose(ImageSource source) async {
    if (busy) return;
    setState(() => busy = true);
    try {
    final app=AppScope.read(context);
    final generation=app.sessionGeneration, id=widget.id;
    final kind=widget.kind, uploadPath=path;
    bool sameTarget()=>mounted&&app.signedIn&&app.sessionGeneration==generation&&widget.id==id&&widget.kind==kind;
    final picked = await ImagePicker().pickImage(source: source,
        preferredCameraDevice:kind=='user'?CameraDevice.front:CameraDevice.rear,
        imageQuality: 83, maxWidth: 1200, maxHeight: 1200);
    if (picked == null || !sameTarget()) return;
    final data = await picked.readAsBytes();
    if (!sameTarget()) return;
    final cropped = widget.kind=='user' ? await cropProfilePhoto(context,data) : null;
    if (!sameTarget() || (kind=='user' && cropped==null)) return;
    final preview = widget.kind=='user' ? true : await showDialog<bool>(context: context, builder: (ctx) => AlertDialog(
      title: const Text('Use this photo?'),
      content: Image.memory(data, height: 230, fit: BoxFit.contain),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Save photo')),
      ],
    ));
    if (preview != true || !sameTarget()) return;
      final mime = picked.name.toLowerCase().endsWith('.png') ? 'image/png' : 'image/jpeg';
      final result=await app.api.upload(uploadPath, cropped==null?picked.name:'profile.png', cropped??data, cropped==null?mime:'image/png');
      if(result is! Map || result['ok']!=true){
        throw const ApiException(0,'The server did not confirm the photo. Please retry.');
      }
      final revision=(result['revision'] as num?)?.toInt();
      if(revision==null||revision<=0){
        throw const ApiException(0,'The server did not return a valid photo revision.');
      }
      if(app.sessionGeneration!=generation||!app.signedIn)return;
      // Publish the confirmed revision before refreshing the rest of the account.
      if(sameTarget()){
        loadGeneration++;
        setState((){bytes=cropped??data;savedRevision=revision;loadFailed=false;});
      }
      if(kind=='user')app.recordOwnPhotoRevision(id,revision,generation);
      if (sameTarget()) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Photo saved')));
      unawaited(_refreshAfterSave(app));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Photo not saved: $e')));
    } finally { if (mounted) setState(() => busy = false); }
  }

  Future<void> _refreshAfterSave(AppController app) async {
    try{await app.refresh();}catch(_){/* The confirmed revision is already visible. */}
  }

  Future<void> _remove() async {
    if (busy) return;
    final confirmed = await showDialog<bool>(context: context, builder: (ctx) => AlertDialog(
      title: const Text('Remove photo?'),
      content: const Text('Your current photo will be removed.'),
      actions: [TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
        TextButton(onPressed: () => Navigator.pop(ctx, true), child: Text('Remove', style: TextStyle(color: Theme.of(ctx).colorScheme.error)))],
    ));
    if (confirmed != true || !mounted || busy) return;
    setState(() => busy = true);
    try {
      final app = AppScope.read(context);
      final generation=app.sessionGeneration, id=widget.id, kind=widget.kind;
      await app.api.request(path, method: 'DELETE');
      if(app.sessionGeneration!=generation||!app.signedIn)return;
      if (mounted&&widget.id==id&&widget.kind==kind) {
        loadGeneration++; setState((){bytes=null;savedRevision=0;loadFailed=false;});
      }
      if(kind=='user')app.recordOwnPhotoRevision(id,0,generation);
      unawaited(_refreshAfterSave(app));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Unable to remove photo: $e')));
    } finally { if (mounted) setState(() => busy = false); }
  }

  Future<void> _photoOptions() async {
    if (busy) return;
    final choice = await showModalBottomSheet<String>(context: context, showDragHandle: true,
      isScrollControlled:true, useSafeArea:true,
      builder: (ctx) => SafeArea(child: Padding(padding: const EdgeInsets.fromLTRB(12, 0, 12, 16),
        child: ListView(shrinkWrap:true, children: [
          Padding(padding: const EdgeInsets.all(12), child: Text(widget.kind == 'user' ? 'Profile photo' : 'Property photo', style: Theme.of(ctx).textTheme.titleLarge)),
          ListTile(leading: const Icon(Icons.camera_alt_outlined), title: const Text('Take a photo'), onTap: () => Navigator.pop(ctx, 'camera')),
          ListTile(leading: const Icon(Icons.photo_library_outlined), title: const Text('Choose from gallery'), onTap: () => Navigator.pop(ctx, 'gallery')),
          if (widget.revision > 0 || bytes != null) ListTile(leading: Icon(Icons.delete_outline, color: Theme.of(ctx).colorScheme.error),
            title: Text('Remove photo', style: TextStyle(color: Theme.of(ctx).colorScheme.error)), onTap: () => Navigator.pop(ctx, 'remove')),
        ]))));
    if (!mounted || busy) return;
    if (choice == 'camera') await _choose(ImageSource.camera);
    if (choice == 'gallery') await _choose(ImageSource.gallery);
    if (choice == 'remove') await _remove();
  }

  @override
  Widget build(BuildContext context) {
    final preview = ClipRRect(
      borderRadius: BorderRadius.circular(widget.kind == 'user' ? widget.size : 12),
      child: SizedBox(width: widget.size, height: widget.size,
        child: bytes == null
          ? ColoredBox(color: Theme.of(context).colorScheme.surfaceContainerHighest,
              child: Icon(widget.kind == 'user' ? Icons.person : Icons.apartment,
                size: widget.size * .48))
          : Image.memory(bytes!, width: widget.size, height: widget.size, fit: BoxFit.cover,
              errorBuilder:(_,__,___)=>const Icon(Icons.person_outline))),
    );
    if (!widget.editable) return widget.viewable && bytes!=null ? InkWell(
      borderRadius:BorderRadius.circular(widget.size), onTap:()async{
        final image=bytes!;
        if(widget.protectPreview)await ScreenPrivacy.acquire();
        try {
          if(!mounted)return;
          await showManagedDialog<void>(context:context,builder:(ctx)=>Dialog(child:Column(mainAxisSize:MainAxisSize.min,children:[
            Align(alignment:Alignment.centerRight,child:IconButton(onPressed:()=>Navigator.pop(ctx),icon:const Icon(Icons.close),tooltip:'Close photo')),
            Flexible(child:Padding(padding:const EdgeInsets.all(12),child:Image.memory(image,fit:BoxFit.contain,errorBuilder:(_,__,___)=>const Text('Photo unavailable')))),
          ])));
        }finally{if(widget.protectPreview)await ScreenPrivacy.release();}
      },child:preview):preview;
    final colors = Theme.of(context).colorScheme;
    return Column(mainAxisSize: MainAxisSize.min, children: [
      Stack(clipBehavior: Clip.none, alignment: Alignment.center, children: [
        preview,
        if (busy) const CircularProgressIndicator(),
        Positioned(right: -5, bottom: -5, child: Material(
          color: colors.surface, shape: const CircleBorder(),
          child: Padding(padding: const EdgeInsets.all(3), child: IconButton.filled(
            tooltip: 'Edit photo', onPressed: busy ? null : _photoOptions,
            icon: const Icon(Icons.camera_alt_outlined),
          )),
        )),
      ]),
      const SizedBox(height: 10),
      TextButton(onPressed: busy ? null : _photoOptions, child: const Text('Edit photo')),
      if(loadFailed&&!busy)TextButton.icon(onPressed:_load,icon:const Icon(Icons.refresh),label:const Text('Retry photo')),
    ]);
  }
}
