import 'hotel_photo.dart';

abstract interface class HotelPhotoRepository {
  Future<HotelPhoto?> findPhoto(String hotelId);
}
