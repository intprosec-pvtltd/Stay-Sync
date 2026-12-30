import '../../core/managed_dialog.dart';
import '../../core/localization.dart';
import 'package:file_picker/file_picker.dart';
import 'package:image_picker/image_picker.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../../core/screen_privacy.dart';
import '../../app/controller.dart';
import '../../core/design.dart';

/// Manual review by the correct PG owner. Not DigiLocker verification.
class IdentityProofPage extends StatefulWidget {
  const IdentityProofPage({super.key, this.residentId,this.documentFirst=false});
  final bool documentFirst;
  final int? residentId;

  @override
  State<IdentityProofPage> createState() => _IdentityProofPageState();
}

class _IdentityProofPageState extends State<IdentityProofPage> {
  static const plum = Color(0xFF3B1E3F);
  static const green = Color(0xFF167547);
  static const red = Color(0xFFC03540);
  static const blue = Color(0xFF2458A6);

  List<Map<String, dynamic>> proofs = [];
  bool loading = true;
  bool uploading = false;
  bool consent = false;
  bool requested = false;
  Map<String,dynamic>? portrait;
  String? error;

  bool get ownerView => widget.residentId != null;

  Map<String, dynamic>? get latest => proofs.isEmpty ? null : proofs.first;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (!requested) {
      requested = true;
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) refresh();
      });
    }
  }

  Future<void> refresh() async {
    if (!mounted) return;
    setState(() { loading = true; error = null; });
    try {
      final app = AppScope.of(context);
      final path = ownerView
          ? '/identity/residents/${widget.residentId}/proofs'
          : '/identity/proofs/me';
      final response = await app.api.request(path);
      final portraitResult = await app.api.request(ownerView
          ? '/identity/residents/${widget.residentId}/portrait'
          : '/identity/portrait/me');
      if (!mounted) return;
      setState(() {
        portrait = portraitResult is Map ? Map<String,dynamic>.from(portraitResult) : null;
        proofs = (response as List)
            .map((v) => Map<String, dynamic>.from(v as Map)).toList();
        consent = false;
      });
    } catch (e) {
      if (mounted) setState(() => error = '$e');
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  ({String name, Uint8List data, String mime})? pendingPortrait, pendingDocument;
  bool replacingPortrait=false;
  bool get needsPortrait => replacingPortrait || portrait == null || portrait?['status']=='rejected';
  bool get needsDocument => latest == null || latest?['status']=='rejected';
  Future<void> chooseProof(bool photo, String source) async {
    if(uploading||ownerView)return;
    try{
      String name;
      Uint8List bytes;
      if(source=='document'){
        final result=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:photo?['jpg','jpeg','png']:['pdf','jpg','jpeg','png'],withData:true);
        if(result==null)return;
        final file=result.files.single;
        if(file.bytes==null)throw Exception('Unable to read file');
        name=file.name;bytes=file.bytes!;
      }else{
        final x=await ImagePicker().pickImage(source:source=='camera'?ImageSource.camera:ImageSource.gallery,
          preferredCameraDevice:photo?CameraDevice.front:CameraDevice.rear,imageQuality:85,maxWidth:1800);
        if(x==null)return;
        name=x.name;bytes=await x.readAsBytes();
      }
      if(!mounted)return;
      final mime=switch(name.toLowerCase().split('.').last){
        'jpg'||'jpeg'=>'image/jpeg','png'=>'image/png','pdf'=>'application/pdf',_=>'',
      };
      if(mime.isEmpty||(photo&&mime=='application/pdf')||bytes.isEmpty||bytes.length>(photo?2:5)*1024*1024){
        feedback(context,photo?'Choose a JPG or PNG photo under 2 MB.':'Choose a JPG, PNG or PDF under 5 MB.');return;
      }
      final selected=(name:name,data:bytes,mime:mime);
      setState((){if(photo){pendingPortrait=selected;}else{pendingDocument=selected;}});
    }catch(e){if(mounted)feedback(context,e);}
  }
  Future<void> submit() async {
    if(ownerView||uploading||!consent||(needsPortrait&&pendingPortrait==null)||(needsDocument&&pendingDocument==null))return;
    setState(()=>uploading=true);
    final app=AppScope.read(context);
    try{
      final photo=pendingPortrait, document=pendingDocument;
      if(needsPortrait&&photo!=null){
        await app.api.upload('/identity/portrait',photo.name,photo.data,photo.mime);
        if(mounted)setState((){pendingPortrait=null;replacingPortrait=false;});
      }
      if(needsDocument&&document!=null){
        await app.api.upload('/identity/proofs',document.name,document.data,document.mime);
        if(mounted)setState(()=>pendingDocument=null);
      }
      if(mounted){await refresh();if(mounted)feedback(context,'Verification submitted for owner review.');}
      await app.refresh();
    }catch(e){
      if(mounted){await refresh();if(mounted)feedback(context,'Submission incomplete: $e. Retry any missing proof.');}
    }finally{if(mounted)setState(()=>uploading=false);}
  }

  Future<void> view(Map<String, dynamic> proof) async {
    try {
      final bytes = await AppScope.read(context).api
          .download('/identity/proofs/${proof['id']}/file');
      if (!mounted) return;
      if ('${proof['mime']}'.startsWith('image/')) {
        await _previewImage(bytes, 'Identity document');
      } else {
        final allow = await showDialog<bool>(context: context,
          builder: (ctx) => AlertDialog(
            title: const Text('Open identity PDF?'),
            content: const Text('This document is private. Open it only in a trusted app.'),
            actions: [
              TextButton(onPressed: () => Navigator.pop(ctx, false),
                child: const Text('Cancel')),
              FilledButton(onPressed: () => Navigator.pop(ctx, true),
                child: const Text('Open PDF')),
            ],
          ));
        if (allow == true) {
          if(!mounted)return;
          await openPrivatePdf(bytes);
        }
      }
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Cannot open document: $e')));
    }
  }

  Future<void> savePrivateFile(String path, String mime, String name) async {
    try {
      final bytes=await AppScope.read(context).api.download(path);
      if(!mounted)return;
      await saveBytes(context,bytes,name);
    } catch (_) {
      if(mounted)feedback(context,'Unable to save file. Please try again.');
    }
  }

  Future<void> review(Map<String, dynamic> proof, String decision) async {
    if (loading || latest?['id'] != proof['id'] || proof['status'] != 'pending') return;
    try {
      final accepted = await showManagedDialog<bool>(context: context,
        builder: (ctx) => AlertDialog(
          title: Text(decision == 'approved' ? 'Approve document?' : 'Reject document?'),
          content: Column(mainAxisSize: MainAxisSize.min, children: [
            Text(decision == 'approved'
              ? 'Confirm that you manually reviewed this resident document.'
              : 'The resident can upload a replacement only after rejection.'),
          ]),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel')),
            FilledButton(
              style: FilledButton.styleFrom(
                backgroundColor: decision == 'approved' ? green : red),
              onPressed: () => Navigator.pop(ctx, true),
              child: Text(decision == 'approved' ? 'Approve' : 'Reject')),
          ],
        ));
      if (accepted != true || !mounted) return;
      await AppScope.read(context).api.request(
        '/identity/proofs/${proof['id']}/review', method: 'POST',
        body: {'decision': decision, 'note': ''});
      await refresh();
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(decision == 'approved' ? 'Document approved.' : 'Document rejected. Resident may resubmit.')));
    } catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('Review failed: $e')));
    }
  }

  Widget _status(Map<String, dynamic> proof) {
    final status = '${proof['status']}';
    final approved = status == 'approved';
    final rejected = status == 'rejected';
    final color = approved ? green : rejected ? red : blue;
    final title = approved ? 'Approved' : rejected ? 'Rejected' : 'Pending review';
    final icon = approved
        ? Icons.verified_outlined
        : rejected ? Icons.error_outline : Icons.hourglass_top_rounded;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(color: color.withValues(alpha: .09),
        borderRadius: BorderRadius.circular(12)),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Icon(icon, color: color, size: 19),
        const SizedBox(width: 7),
        Text(title, style: TextStyle(color: color, fontWeight: FontWeight.w700)),
      ]),
    );
  }

  Widget _proofCard(Map<String, dynamic> proof, {required bool current}) {
    final note = '${proof['review_note'] ?? ''}'.trim();
    final status = '${proof['status']}';
    return Surface(child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (current) const Padding(
          padding: EdgeInsets.only(bottom: 9),
          child: Text('CURRENT SUBMISSION',
            style: TextStyle(fontSize: 11, fontWeight: FontWeight.w800,
              letterSpacing: 1, color: plum))),
        Text('${proof['filename']}',
          overflow: TextOverflow.ellipsis, maxLines: 2,
          style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800)),
        const SizedBox(height: 12),
        _status(proof),
        if (ownerView) ...[
          const SizedBox(height: 9),
          const Text('Manual PG owner review.', style: TextStyle(fontSize:12)),
        ],
        if (note.isNotEmpty) Padding(
          padding: const EdgeInsets.only(top: 10),
          child: Text('Owner note: $note')),
        const SizedBox(height: 14),
        Row(children:[
          Expanded(child:OutlinedButton.icon(onPressed:()=>view(proof),
            icon:const Icon(Icons.visibility_outlined),label:const Text('Open'))),
          if(ownerView)...[
            const SizedBox(width:10),
            Expanded(child:OutlinedButton.icon(
              onPressed:()=>savePrivateFile('/identity/proofs/${proof['id']}/file','${proof['mime']}','identity-proof.${proof['mime']=='application/pdf'?'pdf':proof['mime']=='image/png'?'png':'jpg'}'),
              icon:const Icon(Icons.download_outlined),label:const Text('Download'))),
          ],
        ]),
        if (ownerView && current && status == 'pending') ...[
          const SizedBox(height: 10),
          Row(children: [
            Expanded(child: FilledButton.icon(
              style: FilledButton.styleFrom(
                backgroundColor: red, foregroundColor: Colors.white),
              onPressed: () => review(proof, 'rejected'),
              icon: const Icon(Icons.cancel_outlined),
              label: Text(tr(context,'Reject')))),
            const SizedBox(width: 10),
            Expanded(child: FilledButton.icon(
              style: FilledButton.styleFrom(
                backgroundColor: green, foregroundColor: Colors.white),
              onPressed: () => review(proof, 'approved'),
              icon: const Icon(Icons.check_circle_outline),
              label: Text(tr(context,'Approve')))),
          ]),
        ],
      ],
    ));
  }

  Future<void> openPrivatePdf(Uint8List bytes) async {
    await const MethodChannel('staysync/files').invokeMethod<void>('openPdf',bytes);
  }

  Future<void> _previewImage(Uint8List bytes, String title, {bool protect=false}) async {
    if(protect)await ScreenPrivacy.acquire();
    try {
    if(!mounted)return;
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => Dialog(
        clipBehavior: Clip.antiAlias,
        child: SizedBox(
          width: 420,
          height: MediaQuery.sizeOf(dialogContext).height * .68,
          child: Column(children: [
            Padding(
              padding: const EdgeInsets.only(left: 16, right: 4),
              child: Row(children: [
                Expanded(child: Text(title, style: Theme.of(dialogContext).textTheme.titleMedium)),
                IconButton(
                  tooltip: 'Close preview',
                  onPressed: () => Navigator.of(dialogContext).pop(),
                  icon: const Icon(Icons.close),
                ),
              ]),
            ),
            Expanded(child: InteractiveViewer(
              child: Center(child: Image.memory(bytes, fit: BoxFit.contain)),
            )),
          ]),
        ),
      ),
    );
    } finally {if(protect)await ScreenPrivacy.release();}
  }

  Future<void> viewPortrait() async {
    if(portrait==null)return;
    try{
      final bytes=await AppScope.read(context).api.download('/identity/portrait/${portrait!['id']}/file');
      if(!mounted)return;
      await _previewImage(bytes, 'Resident photograph',protect:true);
    }catch(e){if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Cannot open photograph.')));}
  }

  Future<void> reviewPortrait(String decision) async {
    if(portrait==null||portrait!['status']!='pending')return;
    final confirmed=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:Text(decision=='approved'?'Approve photograph?':'Request a new photograph?'),
      content:const Text('This action is recorded for the resident.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),
        FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Confirm'))]));
    if(confirmed!=true||!mounted)return;
    try{
      await AppScope.read(context).api.request('/identity/portrait/${portrait!['id']}/review',
        method:'POST',body:{'decision':decision,'note':''});
      await refresh();
    }catch(e){if(mounted)ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content:Text('Unable to review photograph.')));}
  }

  Widget _portraitCard()=>Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.start,children:[
    const Text('Passport-size photograph',style:TextStyle(fontSize:17,fontWeight:FontWeight.w800)),
    const SizedBox(height:8),
    Text(portrait==null?'Not submitted':'Status: ${portrait!['status']}',
      style:const TextStyle(fontSize:14)),
    const SizedBox(height:10),
    if(portrait!=null)Row(children:[
      Expanded(child:OutlinedButton.icon(onPressed:viewPortrait,
        icon:const Icon(Icons.visibility_outlined),label:const Text('View photo'))),
      if(ownerView)...[
        const SizedBox(width:10),
        Expanded(child:OutlinedButton.icon(
          onPressed:()=>savePrivateFile('/identity/portrait/${portrait!['id']}/file','${portrait!['mime']??'image/jpeg'}','resident-photo.${portrait!['mime']=='image/png'?'png':'jpg'}'),
          icon:const Icon(Icons.download_outlined),label:const Text('Download'))),
      ],
    ]),
    const SizedBox(height:12),
    if(ownerView&&portrait?['status']=='pending')Row(children:[
      Expanded(child:FilledButton(onPressed:()=>reviewPortrait('rejected'),style:FilledButton.styleFrom(backgroundColor:red,foregroundColor:Colors.white),child:const Text('Reject'))),
      const SizedBox(width:10),
      Expanded(child:FilledButton(onPressed:()=>reviewPortrait('approved'),style:FilledButton.styleFrom(backgroundColor:green,foregroundColor:Colors.white),child:const Text('Approve'))),
    ]),
  ]));

  Widget _proofInput(bool photo) {
    final selected=photo?pendingPortrait:pendingDocument;
    final title=photo?'Resident photograph':'Identity document';
    return Surface(child:Column(crossAxisAlignment:CrossAxisAlignment.stretch,children:[
      Row(children:[Icon(photo?Icons.person_outline:Icons.badge_outlined,color:Theme.of(context).colorScheme.primary),
        const SizedBox(width:10),Expanded(child:Text(title,style:Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight:FontWeight.w800))),
        if(selected!=null)const Icon(Icons.check_circle,color:green)]),
      const SizedBox(height:8),
      if(selected!=null)...[
        if(selected.mime.startsWith('image/'))GestureDetector(onTap:()=>_previewImage(selected.data,title,protect:photo),child:ClipRRect(borderRadius:BorderRadius.circular(12),child:Image.memory(selected.data,height:132,fit:BoxFit.contain))),
        Text(selected.name,maxLines:1,overflow:TextOverflow.ellipsis),
        if(selected.mime=='application/pdf')TextButton.icon(onPressed:()async{
          final allow=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Preview private PDF?'),content:const Text('Open only in a trusted app.'),actions:[
            TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancel')),
            FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Open PDF'))]));
          if(allow!=true||!mounted)return;
          try{await openPrivatePdf(selected.data);}catch(e){if(mounted)feedback(context,e);}
        },icon:const Icon(Icons.visibility_outlined),label:const Text('Preview PDF')),

        const Text('Ready to submit',style:TextStyle(color:green)),
      ]else Text(photo?'Take a clear face photo or select one.':'Photograph your ID or upload a PDF.'),
      const SizedBox(height:8),
      OutlinedButton.icon(
        onPressed:uploading?null:() async {
          final source=await showModalBottomSheet<String>(
            context:context,
            useSafeArea:true,
            showDragHandle:true,
            builder:(ctx)=>SafeArea(child:Wrap(children:[
              ListTile(leading:const Icon(Icons.camera_alt_outlined),title:const Text('Camera'),onTap:()=>Navigator.pop(ctx,'camera')),
              ListTile(leading:const Icon(Icons.photo_library_outlined),title:const Text('Gallery'),onTap:()=>Navigator.pop(ctx,'gallery')),
              ListTile(leading:const Icon(Icons.folder_open_outlined),title:Text(photo?'Image file':'Document'),onTap:()=>Navigator.pop(ctx,'document')),
            ])),
          );
          if(source!=null&&mounted)await chooseProof(photo,source);
        },
        icon:const Icon(Icons.add_circle_outline),
        label:Text(selected==null?(photo?'Upload photo':'Upload document'):'Replace file'),
      ),
      if(!photo)const Text('Use masked Aadhaar or another accepted ID. Never upload unmasked Aadhaar.',style:TextStyle(fontSize:12)),
    ]));
  }

  Widget _residentSummary(Map<String, dynamic> proof) {
    final status = '${proof['status']}';
    final message = switch (status) {
      'approved' => 'Approved by your PG owner.',
      'rejected' => 'Rejected. Upload a replacement below.',
      _ => 'Awaiting PG owner review.',
    };
    return Surface(child: Column(
      crossAxisAlignment: CrossAxisAlignment.start, children: [
      _status(proof),
      const SizedBox(height: 12),
      Text(message),
      const SizedBox(height: 12),
      Text('${proof['filename']}', maxLines: 2,
        overflow: TextOverflow.ellipsis,
        style: const TextStyle(fontWeight: FontWeight.w700)),
      if ('${proof['review_note'] ?? ''}'.trim().isNotEmpty) ...[
        const SizedBox(height: 8),
        Text('Owner note: ${proof['review_note']}'),
      ],
      const SizedBox(height: 12),
      OutlinedButton.icon(
        onPressed: () => view(proof),
        icon: const Icon(Icons.visibility_outlined),
        label: const Text('View submitted proof')),
    ]));
  }

  @override
  Widget build(BuildContext context) => PageBody(
    title: ownerView ? 'Resident verification' : 'Complete your verification',
    subtitle: ownerView
        ? 'Documents submitted by this resident. Only your PG team can review.'
        : 'Both your photograph and identity document are required.',
    refresh: refresh,
    children: [
      if (loading) const Center(child: CircularProgressIndicator()),
      if (error != null) Surface(child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Unable to check document status: $error'),
          TextButton(onPressed: refresh, child: const Text('Try again')),
        ])),
      if (!loading && error == null) ...[
        if (!ownerView) ...[
          if(needsPortrait)...[
            _proofInput(true),
            if(replacingPortrait)TextButton(onPressed:uploading?null:()=>setState((){replacingPortrait=false;pendingPortrait=null;}),child:const Text('Cancel photo replacement')),
          ]else ...[
            _portraitCard(),
            if(portrait?['status']=='approved')TextButton(onPressed:uploading?null:()=>setState(()=>replacingPortrait=true),child:const Text('Change photograph')),
          ],
          if(needsDocument)_proofInput(false) else if(latest!=null)_residentSummary(latest!),
          if(needsPortrait||needsDocument)...[
            Surface(child:CheckboxListTile(
              contentPadding:EdgeInsets.zero,value:consent,
              onChanged:uploading?null:(v)=>setState(()=>consent=v??false),
              title:const Text('I agree to share these proofs with my PG owner for review.'),
              controlAffinity:ListTileControlAffinity.leading)),
            FilledButton.icon(onPressed:uploading||!consent||(needsPortrait&&pendingPortrait==null)||(needsDocument&&pendingDocument==null)?null:submit,
              icon:uploading?const SizedBox(width:18,height:18,child:CircularProgressIndicator(strokeWidth:2)):const Icon(Icons.check_circle_outline),
              label:Text(uploading?'Submitting…':'Submit verification')),
          ],
        ] else ...[
          if(!widget.documentFirst)_portraitCard(),
          if (proofs.isEmpty) const Surface(
            child: Text('This resident has not submitted an ID proof yet.')),
          for (var i = 0; i < proofs.length; i++) ...[
            _proofCard(proofs[i], current: i == 0),
            const SizedBox(height: 10),
          ],
          if(widget.documentFirst)_portraitCard(),
        ],
      ],
    ],
  );
}
