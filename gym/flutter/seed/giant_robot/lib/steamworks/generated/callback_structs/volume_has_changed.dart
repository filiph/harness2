// ignore_for_file: public_member_api_docs, always_specify_types, avoid_positional_boolean_parameters, avoid_classes_with_only_static_members
import "dart:ffi";

import "package:ffi/ffi.dart";

import "../dl.dart";
import "../typedefs.dart";

@Packed(4)
final class VolumeHasChanged extends Struct {
  static int get callbackId => 4002;

  @Float()
  external double newVolume;
}

extension VolumeHasChangedExtensions on Pointer<VolumeHasChanged> {
  double get newVolume => ref.newVolume;
}
