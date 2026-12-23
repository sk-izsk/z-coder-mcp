import SwiftUI
import PhotosUI
import UniformTypeIdentifiers

/// A photo or video from the library, copied out before the system removes its own temporary file.
struct PickedMedia:Transferable {
    let url:URL
    static var transferRepresentation:some TransferRepresentation {
        FileRepresentation(importedContentType:.movie,importing:copy)
        FileRepresentation(importedContentType:.image,importing:copy)
    }
    @Sendable private static func copy(_ received:ReceivedTransferredFile) throws -> PickedMedia {
        let folder=FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at:folder,withIntermediateDirectories:true)
        let url=folder.appendingPathComponent(received.file.lastPathComponent)
        try FileManager.default.copyItem(at:received.file,to:url)
        return PickedMedia(url:url)
    }
}

struct CameraView:UIViewControllerRepresentable {
    let done:(URL?)->Void
    func makeCoordinator() -> Coordinator {Coordinator(done:done)}
    func makeUIViewController(context:Context) -> UIImagePickerController {
        let camera=UIImagePickerController();camera.sourceType = .camera
        camera.mediaTypes=[UTType.image.identifier,UTType.movie.identifier];camera.delegate=context.coordinator
        return camera
    }
    func updateUIViewController(_ controller:UIImagePickerController,context:Context) {}
    final class Coordinator:NSObject,UIImagePickerControllerDelegate,UINavigationControllerDelegate {
        let done:(URL?)->Void
        init(done:@escaping (URL?)->Void) {self.done=done}
        func imagePickerControllerDidCancel(_ picker:UIImagePickerController) {done(nil)}
        func imagePickerController(_ picker:UIImagePickerController,didFinishPickingMediaWithInfo info:[UIImagePickerController.InfoKey:Any]) {
            if let video=info[.mediaURL] as? URL {return done(video)}
            let format=DateFormatter();format.locale=Locale(identifier:"en_US_POSIX");format.dateFormat="yyyy-MM-dd HH.mm.ss"
            let url=FileManager.default.temporaryDirectory.appendingPathComponent("Photo \(format.string(from:.now)).jpg")
            guard let data=(info[.originalImage] as? UIImage)?.jpegData(compressionQuality:0.85),(try? data.write(to:url)) != nil else {return done(nil)}
            done(url)
        }
    }
}
