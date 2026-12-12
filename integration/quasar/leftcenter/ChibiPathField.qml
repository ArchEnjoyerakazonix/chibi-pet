import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../services"
import "../widgets"

TextField {
        id: field
        Layout.fillWidth: true
        Layout.preferredHeight: 38
        leftPadding: 11
        rightPadding: 11
        placeholderText: LocaleService.t("chibi.auto_detection", "Automatic detection")
        placeholderTextColor: AppearanceService.colOnSurfaceVariant
        color: AppearanceService.colOnSurface
        selectedTextColor: AppearanceService.colOnPrimary
        selectionColor: AppearanceService.colPrimary
        font.family: AppearanceService.fontFamily
        font.pixelSize: 12
        selectByMouse: true
        verticalAlignment: TextInput.AlignVCenter
        background: Rectangle {
            radius: 9
            color: AppearanceService.colSurfaceContainer
            border.width: field.activeFocus ? 2 : 1
            border.color: field.activeFocus ? AppearanceService.colPrimary : Qt.alpha(AppearanceService.colOnSurface, 0.13)
        }
    }

