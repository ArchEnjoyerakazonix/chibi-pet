import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "../services"
import "../widgets"

ComboBox {
        id: selector
        Layout.fillWidth: true
        Layout.preferredHeight: 38
        leftPadding: 11
        rightPadding: 32
        font.family: AppearanceService.fontFamily
        font.pixelSize: 12
        Accessible.name: LocaleService.t("chibi.agent_selector_a11y", "Agent for path settings")

        background: Rectangle {
            radius: 9
            color: selector.down ? AppearanceService.colSurfaceContainerHighest : AppearanceService.colSurfaceContainer
            border.width: selector.activeFocus ? 2 : 1
            border.color: selector.activeFocus ? AppearanceService.colPrimary : Qt.alpha(AppearanceService.colOnSurface, 0.13)
        }
        contentItem: Text {
            text: selector.displayText
            font: selector.font
            color: AppearanceService.colOnSurface
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
        }
        indicator: MaterialSymbol {
            x: selector.width - width - 10
            y: (selector.height - height) / 2
            iconSize: 18
            text: selector.popup.visible ? "expand_less" : "expand_more"
            color: AppearanceService.colOnSurfaceVariant
        }
        delegate: ItemDelegate {
            id: option
            required property var modelData
            required property int index
            width: selector.width
            height: 36
            highlighted: selector.highlightedIndex === index
            contentItem: Text {
                leftPadding: 10
                text: option.modelData.label || option.modelData.name
                font: selector.font
                color: AppearanceService.colOnSurface
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
            }
            background: Rectangle {
                radius: 7
                color: option.highlighted ? Qt.alpha(AppearanceService.colPrimary, 0.18) : "transparent"
            }
        }
        popup: Popup {
            y: selector.height + 4
            width: selector.width
            padding: 4
            implicitHeight: Math.min(list.implicitHeight + 8, 180)
            closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent
            background: Rectangle {
                radius: 10
                color: AppearanceService.colSurfaceContainerHigh
                border.width: 1
                border.color: Qt.alpha(AppearanceService.colOnSurface, 0.15)
            }
            contentItem: ListView {
                id: list
                implicitHeight: contentHeight
                clip: true
                model: selector.popup.visible ? selector.delegateModel : null
                currentIndex: selector.highlightedIndex
                ScrollIndicator.vertical: ScrollIndicator {}
            }
        }
    }

