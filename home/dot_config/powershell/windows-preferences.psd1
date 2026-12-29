@{
    User = @(
        @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'; Name = 'EnableTransparency'; Kind = 'DWord'; Value = 0; MinBuild = 19041; MaxBuild = 29999 }
        @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects'; Name = 'VisualFXSetting'; Kind = 'DWord'; Value = 3; MinBuild = 19041; MaxBuild = 29999 }
        @{ Path = 'HKCU:\Control Panel\Desktop\WindowMetrics'; Name = 'MinAnimate'; Kind = 'String'; Value = '0'; MinBuild = 19041; MaxBuild = 29999 }
        @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'; Name = 'TaskbarAnimations'; Kind = 'DWord'; Value = 0; MinBuild = 19041; MaxBuild = 29999 }
        @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'; Name = 'ListviewShadow'; Kind = 'DWord'; Value = 0; MinBuild = 19041; MaxBuild = 29999 }
        @{ Path = 'HKCU:\Control Panel\Desktop'; Name = 'MenuShowDelay'; Kind = 'String'; Value = '20'; MinBuild = 19041; MaxBuild = 29999 }
        @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\ContentDeliveryManager'; Name = 'SystemPaneSuggestionsEnabled'; Kind = 'DWord'; Value = 0; MinBuild = 19041; MaxBuild = 29999 }
        @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Feeds'; Name = 'ShellFeedsTaskbarViewMode'; Kind = 'DWord'; Value = 2; MinBuild = 19041; MaxBuild = 21999 }
        @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'; Name = 'TaskbarAl'; Kind = 'DWord'; Value = 0; MinBuild = 22000; MaxBuild = 29999 }
        @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'; Name = 'TaskbarDa'; Kind = 'DWord'; Value = 0; MinBuild = 22000; MaxBuild = 29999 }
        @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\SearchSettings'; Name = 'IsDynamicSearchBoxEnabled'; Kind = 'DWord'; Value = 0; MinBuild = 22621; MaxBuild = 29999 }
        @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'; Name = 'Start_IrisRecommendations'; Kind = 'DWord'; Value = 0; MinBuild = 22621; MaxBuild = 29999 }
        @{ Path = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced'; Name = 'Start_AccountNotifications'; Kind = 'DWord'; Value = 0; MinBuild = 22621; MaxBuild = 29999 }
    )
    KeyboardSwap = @(
        @{ Path = 'HKLM:\SYSTEM\CurrentControlSet\Control\Keyboard Layout'; Name = 'Scancode Map'; Kind = 'Binary'; Value = @(0, 0, 0, 0, 0, 0, 0, 0, 3, 0, 0, 0, 29, 0, 58, 0, 58, 0, 29, 0, 0, 0, 0, 0); MinBuild = 19041; MaxBuild = 29999 }
    )
}
